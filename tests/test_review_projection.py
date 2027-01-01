"""Mock paired observation facts, independent of any text evaluator."""

from copy import deepcopy
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from jstring import review_projection as projection
from jstring.review_projection import Alignment, brief


_FACT = "input_influence"


def _alignment(model="text"):
    return Alignment("paired", (_FACT,), {"model": model, "mask": 1})


def _site(width=2, language="python"):
    fact = dict(complete=True, status="solved", radices=[2] * width, rows=1 << width)
    return SimpleNamespace(language=language, facts={_FACT: fact})


def _pair(left, right, model="text", width=2, identities=(None, None)):
    alignment = _alignment(model)
    language = "sql" if alignment.order == "column" else "python"
    old, new = _site(width, language), _site(width, language)
    alignment.record(old.facts[_FACT], left, identities[0])
    alignment.record(new.facts[_FACT], right, identities[1])
    alignment.finish()
    return alignment.compare(old, new, [])


class ReviewProjectionTest(TestCase):
    def test_scope(self):
        for model in ("text", "length", "symbol", "structure"):
            self.assertEqual(_alignment(model).order, "position")
        for model in ("sql-text", "sql-length", "sql-structure"):
            self.assertEqual(_alignment(model).order, "column")
        for mode, facts, spec in (("mapped", (_FACT,), {"model": "text"}),
                                  ("paired", (_FACT, "truth"), {"model": "text"}),
                                  ("paired", (_FACT,), None),
                                  ("paired", (_FACT,), {"model": "boolean"})):
            with self.assertRaises(ValueError):
                Alignment(mode, facts, spec)

    def test_all_row_classes_and_private_values(self):
        # On rows 0..4: same, changed, removed, added, same. Rows 5..7 are absent.
        data = _pair({"墨": 0b10101, "笔": 2}, {"蓝": 10, "墨": 0b10001}, width=3)
        self.assertEqual(data, dict(complete=True, status="solved", comparison="changed", rows=8,
                                    same=2, changed=1, removed=1, added=1, excluded=3))
        self.assertEqual(_pair({"蓝": 15}, {"墨": 15})["changed"], 4)
        self.assertEqual(_pair({}, {})["excluded"], 4)
        self.assertEqual(_pair({}, {"纸": 1})["comparison"], "changed")
        for model, value in (("length", 1), ("symbol", True), ("structure", False)):
            data = _pair({value: 3}, {value: 3}, model)
            self.assertEqual((data["comparison"], data["same"], data["excluded"]), ("equal", 2, 2))

    def test_sql_identity_and_erasure(self):
        source = ((b"atelier", b"canvas"), True)
        identity = (source, (b"brush", b"wash"))
        old, new = _site(language="sql"), _site(language="sql")
        alignment = _alignment("sql-text")
        original = deepcopy(old.facts)
        colors = {"蓝色": 15}
        for site in (old, new):
            alignment.record(site.facts[_FACT], colors, identity)
        colors.clear()
        self.assertNotIn("蓝色", repr(alignment))
        self.assertNotIn("brush", repr(alignment))
        alignment.finish()
        self.assertFalse(alignment._ids)
        self.assertFalse(alignment._sources)
        self.assertEqual(old.facts, original)
        delta = alignment.compare(old, new, [])
        self.assertEqual(delta["comparison"], "equal")
        self.assertNotIn("蓝色", repr(delta))
        self.assertNotIn("brush", repr(delta))
        for other in ((source, (b"wash", b"brush")), (source, (b"brush", b"shade")),
                      (((b"panel",), True), identity[1]), None):
            result = _pair({1: 15}, {1: 15}, "sql-length", identities=(identity, other))
            self.assertEqual((result["comparison"], result["status"]), ("unknown", "unsupported"))
            self.assertNotIn("brush", repr(result))

    def test_missing_or_incompatible_reads(self):
        old, new = _site(), _site(3)
        align = _alignment()
        align.record(old.facts[_FACT], {"ink": 1})
        align.record(new.facts[_FACT], {"ink": 1})
        align.finish()
        for a, b, errors in ((old, new, []), (None, old, []), (old, None, []),
                             (old, old, ["paint"]), (old, _site(language="java"), [])):
            result = align.compare(a, b, errors)
            self.assertEqual((result["comparison"], result["status"]), ("unknown", "unsupported"))
        new.facts[_FACT].update(complete=False, status="exhausted")
        self.assertEqual(align.compare(old, new, [])["status"], "exhausted")
        for malformed in ({"ink": 2, "paper": 3}, {"ink": 16}, {"ink": True}):
            self.assertEqual(_pair(malformed, malformed)["comparison"], "unknown")

    def test_budgets_cannot_establish_equality(self):
        for key, cap in (("_MAX_READS", 1), ("_MAX_ROWS", 7), ("_MAX_DISTINCT", 1),
                         ("_MAX_CHARS", 2), ("_MAX_MASKS", 3), ("_MAX_BITS", 15)):
            with self.subTest(limit=key), patch.object(projection, key, cap):
                result = _pair({"pink": 1, "green": 2}, {"pink": 1, "green": 2})
                self.assertEqual((result["status"], result["comparison"]), ("exhausted", "unknown"))
                self.assertEqual(brief(result), {"comparison": "unknown"})

    def test_summary_whitelist_and_consistency(self):
        data = _pair({"蓝": 3}, {"墨": 1})
        data["private"] = "画笔"
        self.assertEqual(brief(data), dict(comparison="changed", rows=4, same=0, changed=1,
                                           added=0, removed=1, excluded=2))
        for changes in (dict(complete=1), dict(status="unsupported"), dict(comparison="equal"),
                        dict(changed=True), dict(excluded=1), dict(removed=-1, excluded=4),
                        dict(rows=65537, excluded=65535), dict(rows=4.0)):
            self.assertEqual(brief(dict(data, **changes)), {"comparison": "unknown"})
