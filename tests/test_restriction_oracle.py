"""Simulated response and mathematics checks. No Java runtime or candidate."""
from copy import deepcopy
import unittest

from evaluation.quality import restriction_oracle as r


def _answer(lo=None, hi=None, **extra):
    return dict(complete=True, reasons=[], interval={"lower": lo, "upper": hi}, **extra)


def _unknown():
    return dict(complete=False, reasons=["not established"])


def _label(kind, *runs):
    return r._shape(kind, r._closed(*runs))


class OracleControls(unittest.TestCase):
    def test_dev_inventory_and_budget(self):
        questions, labels = r.freeze("dev")
        self.assertEqual(len(questions), 52)
        self.assertEqual(set(questions), set(labels))
        self.assertEqual({x["mode"] for x in labels.values()},
                         {"empty", "full", "bound", "set-only", "off-wire"})
        for key, question in questions.items():
            raw = question["sources"][question["file"]].encode()
            start, end = (question["byteOffset"][k] for k in ("start", "end"))
            self.assertTrue(raw[start:end].decode("utf-8"))
            self.assertNotIn(b"@", raw)
            self.assertEqual(question["line"], raw[:start].count(b"\n") + 1)
            self.assertEqual(key, r._sha(question))
            self.assertFalse({"mode", "proof", "family", "type", "runs"} & question.keys())
        with self.assertRaises(ValueError):
            r._enum(lambda x: 1, range(65537))

    def test_disjoint_segment_algebra(self):
        self.assertEqual(r._merge([(1, 4), (7, 10), (3, 7), (1, 1)]), [(1, 10)])
        domain = r._closed(r.TYPES["long"])[0]
        self.assertEqual(r._count(domain), 1 << 64)
        self.assertEqual(r._overlap(domain, [(0, 1), (4, 9)]), 8)
        truth = [(-4, -2), (0, 0), (2, 5)]
        guess = [(-3, 1), (4, 6)]
        self.assertEqual(r._comparison(truth, guess), {"missing": "3", "extra": "3"})
        for i in range(-3, 4):
            for j in range(i, 4):
                actual = set(range(i, j + 1))
                listed = {a for l, h in truth for a in range(l, h + 1)}
                self.assertEqual(r._overlap(truth, [(i, j)]), len(actual & listed))

    def test_exhaustive_image_and_java_arithmetic(self):
        image = r._enum(lambda x: None if x == 0 else r._quot(6, x), range(-3, 4))
        self.assertEqual(image, ([(-6, -6), (-3, -2), (2, 3), (6, 6)], 7, 6))
        self.assertEqual(r._rem(-7, 4), -3)
        self.assertEqual(r._rem(7, -4), 3)
        for name, (low, high) in r.TYPES.items():
            self.assertEqual(r._narrow(high + 1, name), low)
            self.assertEqual(r._narrow(low - 1, name), high)

    def test_holes_and_interval_checked_separately(self):
        label = _label("int", -1, 2, 6)
        verdict, detail, _ = r._decision(label, _answer(-1, 6, values=[-1, 0, 6]))
        self.assertEqual(verdict, "too-narrow")
        self.assertEqual(detail["values"], {"extra": "1", "missing": "1"})
        self.assertEqual(detail["interval"], {"extra": "5", "missing": "0"})
        self.assertEqual(r._decision(label, _answer(2, 6, values=[-1, 2, 6]))[0], "too-narrow")
        self.assertEqual(r._decision(label, _answer(-1, 6, values=[-1, 2, 6]))[0], "exact-set")
        self.assertEqual(r._decision(label, _answer(-1, 6, values=[-1, 0, 2, 6]))[0], "wider-set")
        self.assertEqual(r._decision(label, _answer(-1, 6))[0], "hull-only")
        self.assertEqual(r._decision(label, _answer(-2, 8))[0], "wider-interval")
        self.assertEqual(r._decision(label, _answer(-1, 6, values=[-2, -1, 2, 6]))[0], "inconsistent")

    def test_uninformative_and_empty(self):
        empty = _label("int")
        full = _label("short", r.TYPES["short"])
        widened = _label("long", r.TYPES["short"])
        fact = _answer(-32768, 32767)
        self.assertEqual(r._decision(empty, _unknown())[0], "empty-withheld")
        self.assertEqual(r._decision(empty, fact)[0], "empty-claim")
        self.assertEqual(r._decision(full, _unknown())[0], "withheld")
        self.assertEqual(r._decision(full, fact)[0], "no-information")
        self.assertEqual(r._decision(widened, fact)[0], "exact-interval")
        only = _label("byte", -128, 0, 127)
        self.assertEqual(r._decision(only, _unknown())[0], "set-missed")
        self.assertEqual(r._decision(only, _answer(-128, 127))[0], "no-information")
        self.assertEqual(r._decision(only, dict(complete=True, reasons=[], values=[-128, 0, 127]))[0],
                         "exact-set")

    def test_large_json_endpoint(self):
        edge = r.SAFE
        truth = _label("long", (edge - 1, edge + 2))
        self.assertEqual(r._decision(truth, _answer(edge - 1))[0], "wire-hull")
        self.assertEqual(r._decision(truth, _answer(edge - 1, edge))[0], "too-narrow")
        self.assertEqual(r._decision(truth, _answer(edge - 1, edge + 2))[0], "unsafe-endpoint")
        hidden = _label("long", edge + 8)
        self.assertEqual(r._decision(hidden, _unknown())[0], "wire-withheld")
        self.assertEqual(r._decision(hidden, _answer(lo=1))[0], "wire-estimate")

    def test_missing_malformed_and_bad_ranges(self):
        label = _label("int", 4)
        for answer, expected in (
            (dict(complete=True), "malformed"),
            (_answer(0, 3, values=[True]), "invalid-set"),
            (_answer(0, 4, values=[4, 4]), "invalid-set"),
            (_answer(0, True), "unsafe-endpoint"),
            (_answer(4, 3), "reversed"),
            (dict(_unknown(), interval={}), "leak"),
        ):
            self.assertEqual(r._decision(label, answer)[0], expected)
        self.assertEqual(r._grade({}, {}, None)[0], "absent")

    def test_set_precision_regression_even_with_identical_hull(self):
        label = _label("int", 2, 4)
        exact = r._decision(label, _answer(2, 4, values=[2, 4]))
        wider = r._decision(label, _answer(2, 4))
        refused = r._decision(label, _unknown())
        self.assertEqual(r._delta(exact, wider), "weaker")
        self.assertEqual(r._delta(wider, exact), "stronger")
        self.assertEqual(r._delta(exact, refused), "lost")
        self.assertEqual(r._delta(refused, wider), "new")
        left = r._decision(label, _answer(1, 4))
        right = r._decision(label, _answer(2, 5))
        self.assertEqual(r._delta(left, right), "incomparable")

    def test_detached_prediction_and_replay_integrity(self):
        q = {"line": 4, "file": "Mark.java", "byteOffset": {"start": 8, "end": 10}}
        answers = {"key": {"response": {**q, "language": "java", "facts": {r.FACT: _answer(0, 8)}}}}
        questions = {"key": q}
        labels = {"key": dict(_label("int", (0, 8)), family="simulated")}
        run = dict(engine=r.BASELINE, questions=r._sha(questions), answers=answers, fact=r.FACT, digest=r._sha(answers))
        self.assertEqual(r._score(questions, labels, run)["counts"]["useful"], 1)
        shifted = deepcopy(run)
        shifted["answers"]["key"]["response"]["line"] += 1
        with self.assertRaises(ValueError):
            r._score(questions, labels, shifted, run)
        shifted["digest"] = r._sha(shifted["answers"])
        result = r._score(questions, labels, shifted, run)
        self.assertEqual(result["grades"], {"misaligned": 1})
        self.assertEqual(result["changes"], {"lost": 1})


if __name__ == "__main__":
    unittest.main()
