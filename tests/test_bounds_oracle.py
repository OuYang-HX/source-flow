"""Offline scoring controls only. Never load an engine or the held-out group."""
from copy import deepcopy
import unittest

from evaluation.quality import bounds_oracle as oracle


def _answer(lo=None, hi=None, **extra):
    return dict(complete=True, reasons=[], interval=dict(lower=lo, upper=hi), **extra)


def _unknown():
    return dict(complete=False, reasons=["incomplete"])


class BoundsControls(unittest.TestCase):
    def test_input_digest_and_utf8_spans(self):
        rows = oracle.inventory("dev")["rows"]
        self.assertEqual(len(rows), 85)
        for row in rows:
            site = row["site"]
            raw = row["source"].encode()
            a, b = site["byteOffset"].values()
            self.assertTrue(raw[a:b].decode().strip())
            self.assertEqual(raw[:a].count(b"\n") + 1, site["line"])
            self.assertNotIn(b"@", raw)
            self.assertEqual(oracle._digest([row["source"], site]), row["id"])

    def test_storage_and_java_arithmetic(self):
        for kind, (lo, hi) in oracle.TYPES.items():
            self.assertEqual(oracle._expect(kind, oracle._all(kind))["mode"], "full")
            self.assertEqual(oracle._wrap(hi + 1, kind), lo)
            self.assertEqual(oracle._wrap(lo - 1, kind), hi)
        self.assertEqual(oracle._divide(-11, 3), -3)
        self.assertEqual(oracle._divide(-11, -3), 3)
        self.assertEqual(oracle._rem(-11, 3), -2)
        self.assertEqual(oracle._rem(11, -3), 2)

    def test_promotion_and_no_added_information(self):
        narrow = oracle._expect("int", oracle._all("byte"))
        full = oracle._expect("byte", oracle._all("byte"))
        bounds = _answer(-128, 127)
        self.assertEqual(oracle._grade(full, bounds, legacy=True), "legacy-type")
        self.assertEqual(oracle._grade(full, bounds), "no-information")
        self.assertEqual(oracle._grade(narrow, bounds), "tight")
        self.assertEqual(oracle._grade(narrow, _answer(-130, None)), "wider")
        self.assertEqual(oracle._grade(narrow, _answer(-127, None)), "too-narrow")
        self.assertEqual(oracle._grade(full, _unknown()), "withheld")
        self.assertEqual(oracle._grade(narrow, _unknown()), "missed")

    def test_sparse_support_even_when_hull_is_full(self):
        want = oracle._expect("byte", [-128, 127])
        self.assertEqual(want["mode"], "finite-only")
        self.assertEqual(oracle._grade(want, _answer(-128, 127)), "no-information")
        exact = dict(complete=True, reasons=[], values=[-128, 127])
        self.assertEqual(oracle._grade(want, exact), "exact-set")
        self.assertEqual(oracle._grade(want, {**exact, "values": [-128]}), "missing-value")
        self.assertEqual(oracle._grade(want, {**exact, "values": [-128, 0, 127]}), "wider-set")
        self.assertEqual(oracle._grade(want, _answer(0, 127, values=[-128, 127])), "too-narrow")
        dense = oracle._expect("int", range(4))
        self.assertEqual(oracle._grade(dense, _answer(0, 3, values=[0, 3])), "missing-value")
        self.assertEqual(oracle._grade(dense, _answer(0, 3, values=[0, 1, 2, 3, 4])), "inconsistent-set")

    def test_protect_unreachable_and_large_endpoints(self):
        empty = oracle._expect("int", [])
        self.assertEqual(oracle._grade(empty, _unknown()), "unreachable-withheld")
        self.assertEqual(oracle._grade(empty, _answer(3, 3)), "unreachable-claim")
        big = oracle.LIMIT + 1
        a = oracle._expect("long", [7, big])
        self.assertEqual(oracle._grade(a, _answer(7, None)), "wire-tight")
        self.assertEqual(oracle._grade(a, _answer(7, big)), "unsafe-endpoint")
        self.assertEqual(oracle._grade(a, _answer(7, big - 1)), "too-narrow")
        b = oracle._expect("long", [big])
        self.assertEqual(oracle._grade(b, _answer(1, None)), "json-estimate")
        self.assertEqual(oracle._grade(b, _unknown()), "json-withheld")

    def test_malformed_and_empty_answers(self):
        want = oracle._expect("int", [2])
        self.assertEqual(oracle._grade(want, _answer(1, False)), "unsafe-endpoint")
        self.assertEqual(oracle._grade(want, _answer(2, 1)), "reversed")
        self.assertEqual(oracle._grade(want, {**_unknown(), "interval": {}}), "retained-claim")
        self.assertEqual(oracle._grade(want, dict(complete=True, reasons=[])), "no-information")
        self.assertEqual(oracle._grade(want, dict(complete=True, reasons=[]), legacy=True), "legacy-no-data")
        self.assertEqual(oracle._grade(want, _answer(1, 2, values=[2, True])), "invalid-set")

    def test_answer_alignment_and_degradations(self):
        data = oracle.inventory("dev")
        row = next(r for r in data["rows"] if r["expected"]["mode"] == "narrow")
        data = dict(data, rows=[row])
        lo, hi = (int(row["expected"][k]) for k in ("minimum", "maximum"))

        def fake(fact, result):
            answers = {row["id"]: dict(response={**row["site"], "facts": {fact: result}})}
            return dict(cohort="dev", inventory=data["digest"], engine=oracle.BASELINE,
                        fact=fact, answers=answers, digest=oracle._digest(answers))

        base = fake(oracle.OLD, _answer(lo, hi))
        for answer, expected in ((_unknown(), "lost-bound"), (_answer(lo - 1, hi), "weakened"),
                                 (_answer(lo, hi), "retained")):
            score = oracle.score(data, fake(oracle.NEW, answer), base)
            self.assertEqual(score["changes"], {expected: 1})
        missing = dict(base, answers={}, digest=oracle._digest({}))
        self.assertEqual(oracle.score(data, missing)["grades"], {"missing": 1})
        extra = deepcopy(base)
        extra["answers"]["extra"] = {}
        with self.assertRaises(ValueError):
            oracle.score(data, extra)
        extra["digest"] = oracle._digest(extra["answers"])
        self.assertEqual(oracle.score(data, extra)["extras"], ["extra"])
        off = deepcopy(base)
        off["answers"][row["id"]]["response"]["line"] = 99
        off["digest"] = oracle._digest(off["answers"])
        self.assertEqual(oracle.score(data, off)["grades"], {"wrong-site": 1})


if __name__ == "__main__":
    unittest.main()
