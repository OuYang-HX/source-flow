"""Verify the registered control-flow transfer, including failures after first arrival."""
from copy import deepcopy
from hashlib import sha256
import unittest

from evaluation.quality import (assertion_study, branch_study as study, graph_study, scaling,
                                stable_study, transfer_study)
from evaluation.quality.replay import _json
from evaluation.quality.scaling import digest, read

ROOT = study.ROOT
RECEIPT = "8109ca43feb045484be9cf9f3059404116ce735fa20041b89ef192f4b803e788"


class BranchRelease(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.receipt = read(ROOT / "verification43.json")
        cls.result = study.evidence()

    def test_registered_inputs(self):
        self.assertEqual(digest(ROOT / "verification43.json"), RECEIPT)
        stage = self.receipt["stage"]
        self.assertEqual(stage["currentEngineSha256"], study.ENGINE)
        self.assertEqual((stage["success"], stage["testsRun"], stage["skipped"]), (True, 3034, 0))
        self.assertEqual([p["os"] for p in stage["platforms"]], ["Linux", "Linux", "Windows"])
        self.assertEqual(self.receipt["engineTree"], "bddf210513db17343f2c7397c1e25c94e526af45")
        for name, sha in self.receipt["experiments"].items():
            self.assertEqual(digest(scaling.HERE.parents[1] / name), sha, name)
        self.assertEqual(read(ROOT / "identity.json"), dict(first=study.FIRST, previous=study.OLD, jobs=study.SITES))
        self.assertEqual(self.result, read(ROOT / "observations.json"))

    def test_every_outcome_and_control(self):
        panel = self.result["boards"]["primary"]
        self.assertEqual((panel["selected"], panel["methods"], panel["other"], panel["missed"]), (136, 208, 32, 0))
        self.assertEqual(len(panel["byGroup"]), 18)
        self.assertEqual(panel["changes"], {"exact/exact": 24, "unknown/exact": 96, "unknown/unknown": 8,
                                            "control-unknown/control-retain": 4,
                                            "control-unknown/control-unknown": 4})
        for fact, exact, correct in ((study.LOCAL, 24, 320), (study.FINITE, 120, 1392)):
            part = panel["totals"][fact]
            self.assertEqual((part["exact"], part["unknown"], part["wrong"]), (exact, 128 - exact, 0))
            self.assertEqual((part["inputs"], part["correctModes"], part["modes"]), (728, correct, 1456))
        for k, size, n in (("independent", 21, 292), ("demo", 3, 10)):
            prior = self.result["boards"][k]
            self.assertEqual(prior["changes"], {"exact/exact": size})
            self.assertTrue(all(p["correctModes"] == p["modes"] == n for p in prior["totals"].values()))

    def test_reporting_rejects_missing_helper_or_extra_declaration(self):
        cases = study.trial.boards()["primary"]
        packet = deepcopy(study.raw()["primary"])
        spans = next(a["declarations"] for a in packet["anchors"].values() if len(a["declarations"]) > 1)
        spans.pop(0)
        with self.assertRaisesRegex(ValueError, "unconfirmed question or method"):
            study._board(cases, packet)

    def test_labeled_methods_and_unlabeled_boundary(self):
        result = self.result["public"]
        self.assertEqual(result[study.FINITE], result["combined"])
        self.assertEqual(self.result["publicSites"]["positions"], 98)
        for fact, fp, unknown, unresolved, held in ((study.LOCAL, 54, 86, 82, 38), (study.FINITE, 46, 70, 66, 32)):
            item = result[fact]
            self.assertEqual((item["sites"]["unknown"], item["methodsWithUnknown"]), (unknown, unresolved))
            self.assertEqual(item["unused"], {"methods": 72, "sites": 0})
            self.assertEqual((item["direct"]["unmatched"], len(item["records"])), (0, 94))
            self.assertEqual(item["direct"], item["fallback"])
            overall = item["direct"]["overall"]
            self.assertEqual((overall["positives"], overall["negatives"]), (34, 60))
            for name, errors in (("baseline", 60), ("combined", fp)):
                view = overall[name]
                self.assertEqual((view["tp"], view["fn"], view["fp"], view["tn"]), (34, 0, errors, 60-errors))
            split = item["split"]["held"]["overall"]["combined"]
            self.assertEqual((split["tp"], split["fn"], split["fp"]), (24, 0, held))
        self.assertEqual(self.result["reviewChanges"]["combined"], {
            "positive/kept/kept": 34, "negative/kept/kept": 46, "negative/kept/removed": 8,
            "negative/removed/removed": 6})

    def test_previous_panels_preserved(self):
        diff = read(ROOT / "prior43.json")
        self.assertEqual((diff["before"], diff["after"]), (stable_study.ENGINE, study.ENGINE))
        self.assertEqual(sum(map(len, diff["evidence"].values())), 323)
        self.assertFalse(any(v["changes"] for v in diff["calls"].values()))
        self.assertFalse(any(v["changed"] for v in diff["sites"].values()))
        for tag, earlier in (("39", transfer_study), ("40", graph_study), ("41", assertion_study),
                             ("42", stable_study)):
            for name, sha in self.receipt["protected"][tag].items():
                if name == "summary.json":
                    original = read(earlier.ROOT / name)
                    original["engineSha256"] = study.ENGINE
                    self.assertEqual(sha256(_json(original)).hexdigest(), sha)
                else:
                    self.assertEqual(digest(earlier.ROOT / name), sha)

    def test_raw_timings(self):
        self.assertEqual(scaling.benchmark_times([read(ROOT / ("pr43-" + s + ".json")) for s in "abcdefgh"]),
                         self.receipt["pr"])
        times = study.timings()
        self.assertEqual(times, read(ROOT / "timings.json"))
        for host in times.values():
            for scope, size, both in (("primary", 136, 24), ("public", 98, 12)):
                trial = host[scope]
                self.assertEqual((trial["jobs"], trial["pairs"]), (size, 24))
                for name, count in (("all", size), ("solvedBoth", both), ("other", size - both)):
                    part = trial["groups"][name]
                    self.assertEqual(part["count"], count)
                    for mode in ("cold", "repeat"):
                        self.assertEqual("medianNewOverOld" in part[mode], name == "solvedBoth")
