"""The frozen calibration denominator and selector transport are independent."""
from collections import Counter
from hashlib import sha256
import json
import unittest
from unittest.mock import patch

from evaluation.quality import observations as o
from evaluation.quality.binding_trial import combine


class ObservationTests(unittest.TestCase):
    def test_frozen_population_and_rule_packs(self):
        counts = Counter((row.fact, o.classify(row.fact, row.expected)) for row in o.cases())
        for fact, sizes in {"guards": (288, 108, 24), "loops": (84, 321, 99), "arity": (34, 30, 30),
                            "shifts": (732, 390, 29), "quotients": (257, 187, 504)}.items():
            self.assertEqual(tuple(counts[fact, label] for label in (True, False, None)), sizes)
        self.assertEqual(counts.total(), 3117)
        self.assertEqual(len(o.LANGUAGE), 10)
        self.assertEqual(sha256(b"".join(o.pack(v) for k, v in sorted(o.LANGUAGE.items()))).hexdigest(),
                         o.PACK)
        with patch.dict(o.INPUTS, {"guards": "0" * 64}), self.assertRaisesRegex(ValueError, "guard inputs"):
            list(o.cases())

    def test_unknown_and_ungraded_are_not_clear(self):
        case = o.Case("loops", "x.py", "", 18, None, "persistent")
        results = {(7, 12): ("unknown", False), (18, 27): ("unknown", False), (38, 50): ("remove", False)}
        counts, outcome = o._score(case, results)
        self.assertEqual(outcome, (True, "unknown", False))
        self.assertEqual((counts["otherPositions"], counts["otherReviews"]), (2, 1))
        self.assertEqual((counts["positiveReview"], counts["labelledUnknown"]), (1, 1))
        self.assertEqual(counts["addedMiss"], 0)
        results[18, 28] = "keep", False
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            o._score(case, results)
        self.assertIsNone(o.classify("guards", "unreachable"))
        self.assertIsNone(o.classify("quotients", {"complete": True, "operator": "%"}))
        self.assertIsNone(o.classify("quotients", {"complete": False, "operator": "/"}))

    def test_syntax_omissions_and_new_losses_are_counted_separately(self):
        true = o.Case("guards", "p.js", "", 5, 8, "always-true")
        false = o.Case("guards", "p.js", "", 5, 8, "mixed")
        for case, result, expected in ((true, {}, (1, 0, 0, 0)),
                                       (true, {(5, 7): ("keep", False)}, (1, 0, 0, 0)),
                                       (true, {(5, 8): ("remove", True)}, (0, 1, 0, 1)),
                                       (false, {(5, 8): ("unknown", True)}, (0, 0, 1, 1))):
            counts, _ = o._score(case, result)
            self.assertEqual(tuple(counts[x] for x in ("syntaxMiss", "addedMiss", "negativeReview", "assumed")),
                             expected)
        with self.assertRaisesRegex(ValueError, "inconsistent"):
            o._score(true, {(5, 8): ("out-of-scope", False)})

    def test_failed_or_mismatched_files_cannot_vanish(self):
        sources = {"x.py": "a+b"}
        payload = {"x.py": b"a+b\n" + o._MARKER.encode()}

        def record(family, start, value):
            return json.dumps(dict(file="./x.py", language="Python", severity="info",
                                   ruleId=f"observe-{family}-py", text=value,
                                   range=dict(byteOffset=dict(start=start, end=start + len(value))))).encode()

        def positions(*rows):
            return o._positions("Python", sources, payload, b"\n".join(rows))

        marker = record("transport", 4, o._MARKER)
        row = record("binary", 0, "a+b")
        self.assertEqual(positions(row, marker), {"x.py": [("binary", 0, 3)]})
        for rows in [(), (row,), (marker, marker), (row, row, marker),
                     (marker, record("binary", 0, "a-b")), (marker, record("binary", 4, o._MARKER))]:
            with self.assertRaises(ValueError):
                positions(*rows)

    def test_incomplete_and_conflicting_decisions_cannot_suppress_review(self):
        for fact in o.FAMILIES:
            self.assertEqual(o.action(fact, dict(complete=False, reasons=[])), "unknown")
            self.assertEqual(o.action(fact, dict(complete=True, reasons=["ambiguous"])), "unknown")
        self.assertEqual(combine("clear", "alert"), ("unknown", True))
        self.assertEqual(combine("alert", "clear"), ("unknown", True))
        self.assertEqual(combine("unknown", "alert"), ("alert", False))
        self.assertEqual(combine("clear", "error"), ("error", False))
