"""Offline integrity and denominator checks. No SQL or upstream test execution."""
from unittest import TestCase

from evaluation.quality import public_lineage as study


class LineageEvidence(TestCase):
    def test_frozen_roster(self):
        result = study.observations()
        self.assertEqual(result["roster"], {"eligible":105, "decorated-or-nested":13,
                                          "unqualified-label":2, "external-configuration":1})
        for key, expected in (("total", (105, 47, 58, 6, 72, 113)),
                              ("calibration", (80, 36, 44, 5, 55, 92)),
                              ("heldout", (25, 11, 14, 1, 17, 21))):
            counts = result["groups"][key]
            fields = ("located", "exact", "unknown", "invalid_source", "tp", "unresolved")
            self.assertEqual(tuple(counts[k] for k in fields), expected)
            self.assertEqual(counts["exact"] + counts["wrong"] + counts["unknown"], counts["inputs"])
            self.assertEqual(counts["tp"] + counts["fn"] + counts["unresolved"], counts["expected"])

    def test_missing_and_partial_answers(self):
        data = study.read(study.ROOT / "observations.json")
        k = next(k for k, x in data["answers"].items() if x["status"] == "invalid_source")
        row = data["answers"].pop(k)
        with self.assertRaisesRegex(ValueError, "missing observations"):
            study.score(data)
        data["answers"][k] = dict(row, actual=["partial"])
        with self.assertRaisesRegex(ValueError, "invalid observation"):
            study.score(data)
