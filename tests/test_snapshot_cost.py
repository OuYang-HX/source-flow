"""Deterministic operation-count and mutation checks on teaching snippets."""
import gc
import unittest
import weakref
from copy import deepcopy
from dataclasses import replace
from unittest.mock import patch

from jstring import Inspector
from jstring.domain import Address, Datum, Limit, MAX_EVIDENCE, Step
from jstring.inspection import _detach
from jstring.review_scope import ScopeIndex


def span(source, token):
    start = source.encode().rindex(token.encode())
    return start, start + len(token.encode())


class SnapshotCostTests(unittest.TestCase):
    def test_repeated_scope_lookup_still_returns_a_new_list(self):
        source = "class Palette { int shade() { return 7; } }"
        view = Inspector({"Palette.java": source})
        args = "Palette.java", *span(source, "7")
        item = view.at(*args, facts="syntax")
        self.assertEqual(item["scope"], ["Palette", "shade"])
        item["scope"].clear()
        with patch.object(ScopeIndex, "describe", side_effect=AssertionError):
            answer = view.at(*args, facts="value")
        self.assertEqual(answer["scope"], ["Palette", "shade"])

    def test_language_is_part_of_the_scope_key(self):
        view = Inspector({"grid.c": "int tone(void) { return 3; }"})
        data = view.evaluator.root_of("grid.c")
        start = data.text.index(b"3")
        node = data.named_descendant_for_byte_range(start, start + 1)
        for language in ("c", "python", "c"):
            actual = view._scopes.describe(node, language)
            self.assertEqual(actual, ScopeIndex().describe(node, language))
        self.assertNotEqual(view._scopes.describe(node, "c").names,
                            view._scopes.describe(node, "python").names)

    def test_cache_is_bounded_and_recently_used_names_survive(self):
        source = "def shades():\n" + "".join(f"    tone = {1000+i}\n" for i in range(513))
        view = Inspector({"colors.py": source})
        spans = [span(source, str(1000+i)) for i in range(513)]
        view.at_many("colors.py", spans[:512], facts="syntax")
        view.at_many("colors.py", [spans[0], spans[-1]], facts="syntax")
        original = ScopeIndex.describe
        with patch.object(ScopeIndex, "describe", autospec=True, side_effect=original) as misses:
            hits = view.at_many("colors.py", [spans[0], spans[1]], facts="syntax")
            self.assertEqual(misses.call_count, 1)
            self.assertEqual(misses.call_args.args[1].byte_range, spans[1])
        self.assertEqual([row["scope"] for row in hits], [["shades"], ["shades"]])

    def test_update_keeps_matching_offsets_and_old_units_separate(self):
        before = "def dark():\n    return 5\n"
        after = "def pale():\n    return 5\n"
        args = "tone.py", *span(before, "5")
        files = {"tone.py": after, "grid.py": before}
        old = Inspector({"tone.py": before, "grid.py": before})
        old.at("grid.py", *args[1:], facts="state")
        prior = old.at(*args, facts="state")
        new = old.updated(files)
        self.assertEqual(new.at(*args, facts="state"), Inspector(files).at(*args, facts="state"))
        self.assertEqual(new.at(*args, facts="state")["scope"], ["pale"])
        self.assertEqual(new.at("grid.py", *args[1:], facts="state")["scope"], ["dark"])
        self.assertEqual(prior["scope"], ["dark"])
        self.assertEqual(old.at(*args, facts="state"), prior)
        previous = weakref.ref(old)
        del old
        gc.collect()
        self.assertIsNone(previous())

    def test_evidence_offsets_are_fresh_for_duplicate_ranges(self):
        source = "def inset(wide):\n    if wide:\n        pad=3\n    else:\n        pad=7\n    return pad+2\n"
        view = Inspector({"grid.py": source})
        at = span(source, "pad+2")
        names = "state,constraints,reachability"
        first, second = view.at_many("grid.py", [at, at], facts=names)
        pristine = deepcopy(first)
        state = first["facts"]["state"]
        self.assertEqual(state["value"], [5, 9])
        self.assertTrue(state["evidence"])
        state["evidence"][0]["byteOffset"].clear()
        state["evidence"][0]["role"] = "changed"
        state["value"].clear()
        first["facts"]["constraints"]["interval"].clear()
        first["facts"]["reachability"]["selectedBlocks"].clear()
        self.assertEqual(second, pristine)
        self.assertEqual(view.at("grid.py", *at, facts=names), pristine)

    def test_fallback_copies_extra_and_nested_evidence_fields(self):
        point = dict(file="p.py", role="guard", line=1, byteOffset=dict(start=3, end=5))
        nested = {"inner": [{"items": []}]}
        data = {"evidence": [point, point, dict(point, extra=nested), dict(point, role=nested),
                             dict(point, byteOffset=dict(start=nested, end=5)),
                             dict(point, byteOffset=dict(start=3, end=5, other=nested)),
                             [nested], None], "other": {"evidence": nested}}
        original = deepcopy(data)
        result = _detach(data)
        self.assertEqual(result, original)
        items = result["evidence"]
        items[0]["byteOffset"].clear()
        self.assertEqual(items[1], point)
        for value in (items[2]["extra"], items[3]["role"], items[4]["byteOffset"]["start"],
                      items[5]["byteOffset"]["other"], items[6][0], result["other"]["evidence"]):
            self.assertEqual(value, original["other"]["evidence"])
            value["inner"][0]["items"].append("changed")
        self.assertEqual(data, original)

    def test_step_addition_preserves_all_other_value_fields_and_limits(self):
        view = Inspector({"x.py": "width=2\n"})
        root = view.evaluator.root_of("x.py")
        first = Step("x.py", root, "origin")
        extra = Step("x.py", root, "use")
        for value in (Datum("integer", (2, 5), 2, 5, "non-null"),
                      Datum("reference", ref=Address("x.py", root, (root,)))):
            prior = replace(value, steps=frozenset({first}))
            self.assertIs(prior.via({first}), prior)
            self.assertEqual(prior.via({extra}), replace(prior, steps=frozenset({first, extra})))
            with self.assertRaises(Limit):
                prior.via({Step(str(i), root, "use") for i in range(MAX_EVIDENCE)})
