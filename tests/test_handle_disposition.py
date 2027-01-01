import json
from unittest import TestCase

from jstring import Inspector
from jstring.review import review
from jstring.review_queue import select
from tests.test_review_contract import record
from tests.test_handle_protocol import FILE, OPTIONS, answer, fact, source
from tests.test_observation_batch import ask
from tests.test_text_shape import report


class Disposition(TestCase):
    def test_first_release_is_distinct_from_repeated_release(self):
        src = source("x = newpen(5); y = x; done(y); rub(x); draw(y)",
                     "def done(arg): rub(arg)\n")
        item = fact(src, model="double-release", point="rub(x)")
        self.assertEqual(item["comparison"], "present")
        event = item["events"][item["previousRelease"]]
        self.assertEqual((event["role"], event["handle"], len(event["sites"])), ("release", 0, 2))
        self.assertEqual(fact(src, point="draw(y)", model="double-release")["comparison"], "unknown")
        self.assertEqual(fact(src, point="draw(y)", model="peak-cost", maximum=10)["comparison"], "unknown")

    def test_end_includes_discarded_identities_and_requires_final_marker(self):
        src = source("x = newpen(3); x = newpen(2); rub(x); draw(x)")
        self.assertEqual(fact(src, model="outstanding-end")["outstanding"], [0])
        later = src + "    y = newpen(2)\n"
        self.assertEqual(fact(later, model="outstanding-end")["comparison"], "unknown")
        self.assertEqual(fact(later, model="lost-reference")["comparison"], "present")

    def test_batch_profiles_and_checkpoint_order(self):
        src = source("x = newpen(3); y = x; draw(x); rub(y); x = newpen(8); draw(y)")
        cases = [ask(src, "draw(y)", model="peak-cost", maximum=8),
                 ask(src, "draw(x)", model="peak-cost", maximum=2),
                 ask(src, "draw(y)", model="peak-cost", maximum=7),
                 ask(src, "draw(y)", model="outstanding-end"),
                 ask(src, "rub(y)", model="double-release"), ask(src, "draw(y)"),
                 ask(src, "draw(x)", model="outstanding-end"), ask(src, "draw(y)")]
        ref = Inspector({FILE: src})
        expected = [ref.decide(q).to_dict() for q in cases]
        actual = [x.to_dict() for x in Inspector({FILE: src}).decide_many(cases)]
        self.assertEqual(actual, expected)
        facts = [x["answer"]["facts"]["handle_state"] for x in actual]
        self.assertEqual([f["comparison"] for f in facts],
                         ["absent", "present", "present", "present", "absent", "present", "unknown", "present"])
        self.assertEqual([f["peak"] for f in facts[:3]], [8, 3, 8])

    def test_duplicate_names_and_closed_options(self):
        src = source("x = newpen(2); draw(x)")
        for opts in (dict(model="peak-cost", maximum=True), dict(model="peak-cost", maximum=-1),
                     dict(model="peak-cost", maximum=1048545), dict(model="wrong-family"),
                     dict(model="uncleared-release", clear="rub"), dict(model=["wrong-family"]),
                     dict(model="wrong-family", otherAcquire="bar", otherRelease="bar"),
                     dict(model="released-use", maximum=8)):
            self.assertEqual(answer(src, **opts)["reason"], "invalid_input", opts)

    def test_negative_evidence_is_replayed_before_deferral(self):
        for steps, helpers, point, opts, key, invalid in (
            ("x = newpen(10); draw(x)", "", "draw(x)", dict(model="peak-cost", maximum=10), "witnessEvent", 5),
            ("x = newpen(2); rub(x)", "", "rub(x)", dict(model="double-release"), "previousRelease", 0),
            ("x = newpen(1); rub(x); draw(x)", "", "draw(x)", dict(model="outstanding-end"), "atEnd", False),
            ("x = newpen(9); draw(x); clear(x); rub(x)", "def clear(a): pass\n", "rub(x)",
             dict(model="uncleared-release", clear="clear"), "lastUnclearedWrite", 2),
            ("x = tint(1); wash(x)", "def tint(a): return a\ndef wash(a): pass\n", "wash(x)",
             dict(model="wrong-family", otherAcquire="tint", otherRelease="wash"), "acquiredBy", "acquire")
        ):
            item = report(source(steps, helpers), point, handle=True, options=dict(OPTIONS, **opts))
            self.assertFalse(select(item, "handle-state")[0], opts)
            f = item["items"][0]["after"]["facts"]["handle_state"]
            old = f.pop(key)
            for val in (None, invalid):
                if val is not None:
                    f[key] = val
                self.assertTrue(select(item, "handle-state")[0], opts)
            f[key] = old
            f["events"][0]["units"] = True
            self.assertTrue(select(item, "handle-state")[0], opts)

    def test_review_hides_amounts_unless_enabled(self):
        src = source("x = newpen(9321); draw(x)")
        options = dict(OPTIONS, model="peak-cost", maximum=12004)
        raw = record(FILE, src, "draw(x)", start=src.rindex("draw(x)"))
        for expose in (True, False):
            page = review(None, {FILE: src.encode()}, [raw], facts="handle_state", captures="X",
                          contract=options, include_values=expose)
            self.assertFalse(select(page, "handle-state")[0])
            for token in ("9321", "12004", '"units"', '"peak"', '"current"'):
                self.assertEqual(token in json.dumps(page), expose)
            f = page["items"][0]["after"]["facts"]["handle_state"]
            f["events"][0]["units" if expose else "overBudget"] = True
            self.assertTrue(select(page, "handle-state")[0])

    def test_transferred_write_and_clean_are_ordered(self):
        helpers = ("def clear(a): pass\ndef repaint(a, b):\n    clear(a)\n    draw(b)\n")
        src = source("x = newpen(2); y = x; repaint(x, y); rub(x)", helpers)
        marked = fact(src, point="rub(x)", model="uncleared-release", clear="clear")
        self.assertEqual(marked["comparison"], "present")
        self.assertEqual(marked["events"][marked["lastUnclearedWrite"]]["role"], "use")
        again = src + "    rub(x)\n"
        self.assertEqual(fact(again, point="rub(x)", model="uncleared-release",
                              clear="clear")["comparison"], "unknown")
