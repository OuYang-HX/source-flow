"""The classroom score starts from the original method registry, not from matched positions."""
from copy import deepcopy
import unittest

from evaluation.quality import lesson_study as study, scaling
from evaluation.quality.scaling import digest, read

ROOT = study.ROOT


class LessonRelease(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.receipt = read(ROOT / "check.json")
        cls.result = study.verify()
        cls.views = cls.result["results"]

    def test_registered_records(self):
        self.assertEqual(digest(ROOT / "check.json"),
                         "c12824ec62294b0d1c71c7697eb7c0291e51660a35f804c72b5ac06ae2300ede")
        for name, checksum in self.receipt["experiments"].items():
            self.assertEqual(digest(scaling.HERE.parents[1] / name), checksum)
        self.assertEqual(self.receipt["capture"]["tree"], "2f569db382f1c93b34dae24a7825aa00c8095d75")
        self.assertEqual(self.receipt["capture"]["engine"], study.ENGINE)
        self.assertEqual(self.receipt["hosts"], 3)
        self.assertEqual(self.result["counts"], dict(solved=36, indeterminate=2))
        self.assertEqual(self.result["diagnostics"], {"no selected executable block": 2})
        self.assertEqual((self.result["sites"], self.result["unmatched"], self.result["unrelated"]),
                         (38, 272, 755))

    def test_controls_and_actual_misses(self):
        controls = self.views["ineligible"]
        absent = self.views["no_direct_rule"]
        self.assertEqual(sum(v["counts"]["cases"] for v in controls.values()), 356)
        self.assertEqual(sum(v["counts"]["cases"] for v in absent.values()), 85)
        self.assertEqual(len(self.views["by_cwe"]), 15)
        self.assertEqual({int(k) for k, v in self.views["by_cwe"].items()
                          if v["all"]["audit"]["total_sites"]}, {396, 397, 478, 570, 571})
        total = self.views["overall"]["all"]
        self.assertEqual((total["cases"], total["methods"], total["zero_hit_methods"]), (310, 828, 790))
        self.assertEqual((total["audit"]["unlabeled_methods"], total["audit"]["unlabeled_sites"],
                          total["audit"]["unowned_sites"]), (654, 0, 0))
        for sub, pos, neg, tp, unresolved in (("all", 310, 518, 38, 2),
                                              ("calibration", 80, 144, 10, 0), ("held", 230, 374, 28, 2)):
            v = self.views["overall"][sub]
            self.assertEqual((v["unknown_sites"], v["unknown_methods"]), (unresolved, unresolved))
            for key in ("syntax", "combined"):
                self.assertEqual(v["direct"][key], dict(tp=tp, fp=0, tn=neg, fn=pos-tp))
                self.assertEqual(v["fallback"][key], dict(tp=pos, fp=neg, tn=0, fn=0))

    def test_no_denominator_changes(self):
        captured, replies = study.packets()
        extra = deepcopy(replies)
        extra.pop(next(k for k, rows in replies.items() if rows == []))
        with self.assertRaisesRegex(ValueError, "incomplete answers"):
            study.runtime.grade(captured, extra)
        captured["rules"].pop()
        with self.assertRaisesRegex(ValueError, "changed locator"):
            study.runtime.grade(captured, replies)

    def test_timing_and_warmup(self):
        self.assertEqual(set(self.receipt["times"]), {"linux-a", "linux-b", "windows"})
        for host, summary in self.receipt["times"].items():
            data = read(ROOT / f"{host}.json")
            self.assertEqual(study.timing(data), summary)
            self.assertEqual(summary["samples"], 64)
            data["rows"][0]["replies"] = "invalid"
            with self.assertRaisesRegex(ValueError, "invalid sample"):
                study.timing(data)
