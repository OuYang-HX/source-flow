"""Verify full-support arithmetic evidence, including guards and the earlier archive."""
from hashlib import sha256
import unittest

from evaluation.quality import (assertion_study, graph_study, scaling, stable_study as study, transfer_study)
from evaluation.quality.replay import _json
from evaluation.quality.scaling import digest, read

ROOT = study.ROOT
RECEIPT = "db86452f53454de7f0cde81c684f9b70482064481704f5ca8f896951b0344db6"


class StableRelease(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.receipt = read(ROOT / "verification42.json")
        cls.result = study.evidence()

    def test_frozen_inputs(self):
        self.assertEqual(digest(ROOT / "verification42.json"), RECEIPT)
        stage = self.receipt["stage"]
        self.assertEqual(stage["currentEngineSha256"], study.ENGINE)
        self.assertEqual((stage["success"], stage["testsRun"], stage["skipped"]), (True, 2949, 0))
        self.assertEqual([p["os"] for p in stage["platforms"]], ["Linux", "Linux", "Windows"])
        self.assertEqual(self.receipt["engineTree"], "a17eed37c20488df412c6ef81626d205a4f2be52")
        for name, sha in self.receipt["experiments"].items():
            self.assertEqual(digest(scaling.HERE.parents[1] / name), sha, name)
        self.assertEqual(read(ROOT / "identity.json"), dict(f=study.FIRST, r=study.FIRST, previous=study.PREVIOUS,
                         jobs=study.WORK, changed=0, oldChanged=0, historyChanged=0))

    def test_replayed_rows(self):
        self.assertEqual(self.result["questions"], 430)
        self.assertEqual(self.result, read(ROOT / "observations.json"))
        self.assertEqual(self.result["outcomes"][study.OLD], dict(indeterminate=144, solved=286))
        self.assertEqual(self.result["outcomes"][study.NEW], dict(indeterminate=137, solved=293))
        for group, n in (("primary", 88), ("transfer", 342)):
            record = self.result[group]
            self.assertEqual(len(record["details"]), n)
            self.assertEqual(sum(record["transitions"].values()), n)
            for key, row in record["details"].items():
                self.assertFalse(row["lostStrict"] or row["lostTight"] or row["lostSupport"], key)
            for f in (study.OLD, study.NEW):
                summary = record["scores"][f]["summary"]
                self.assertEqual(summary["total"], n)
                for k in ("invalid", "rawBeyondSafe", "valuesExclude", "intervalExcludes"):
                    self.assertEqual(summary[k], 0, k)

    def test_all_primary_values(self):
        result = self.result["primary"]
        self.assertEqual(result["changes"], dict(bothAbsent=11, narrower=26, newAbstention=1, newAnswer=5, same=45))
        self.assertEqual(result["transitions"]["vacuous/protected"], 1)
        for f, expected in ((study.OLD, (7, 17, 54, 12, 4)), (study.NEW, (37, 48, 28, 7, 5))):
            grades = result["scores"][f]
            top = grades["summary"]
            counts = top["metrics"]
            self.assertEqual((counts["exact-set"]+counts["exact-interval"], top["extremaTight"],
                              counts["wide"], counts["unknown"], counts["protected"]), expected)
            self.assertEqual(grades["by"]["track"]["core"]["total"], 60)
            self.assertEqual(grades["by"]["track"]["protection"]["total"], 28)
            self.assertEqual(len(grades["by"]["family"]), 17)
        self.assertEqual(result["scores"][study.NEW]["summary"]["metrics"]["extra-values"], 1)

    def test_transfer_preserves_unsolved_and_empty_claims(self):
        result = self.result["transfer"]
        self.assertEqual(result["changes"], dict(same=204, bothAbsent=125, narrower=10, newAnswer=3))
        for f, exact, wide, unknown in ((study.OLD, 173, 11, 59), (study.NEW, 186, 1, 56)):
            counts = result["scores"][f]["summary"]["metrics"]
            self.assertEqual(counts["exact-set"] + counts["exact-interval"], exact)
            self.assertEqual((counts["wide"], counts["unknown"], counts["tight-hull"]), (wide, unknown, 25))
            self.assertEqual((counts["protected"], counts["vacuous"]), (69, 5))

    def test_different_support_cannot_be_hidden_by_equal_bounds(self):
        def image(*values):
            return {"intersection": study.prior.points(*values)}
        a, b, c = image(-2, 1, 2), image(-2, 0, 2), image(-2, 0, 1, 2)
        self.assertEqual(study._change(a, b), "incomparable")
        self.assertEqual(study._change(a, c), "wider")
        self.assertEqual(study._change(c, a), "narrower")
        self.assertEqual(study._change(a, a), "same")

    def test_protected_results(self):
        diff = read(ROOT / "prior42.json")
        self.assertEqual((diff["before"], diff["after"]), (assertion_study.ENGINE, study.ENGINE))
        self.assertEqual(sum(map(len, diff["evidence"].values())), 323)
        self.assertFalse(any(v["changes"] for v in diff["calls"].values()))
        self.assertFalse(any(v["changed"] for v in diff["sites"].values()))
        for tag, earlier in (("39", transfer_study), ("40", graph_study), ("41", assertion_study)):
            for name, sha in self.receipt["protected"][tag].items():
                if name == "summary.json":
                    original = read(earlier.ROOT / name)
                    original["engineSha256"] = study.ENGINE
                    self.assertEqual(sha256(_json(original)).hexdigest(), sha)
                else:
                    self.assertEqual(digest(earlier.ROOT / name), sha)

    def test_raw_timings(self):
        self.assertEqual(scaling.benchmark_times([read(ROOT / ("pr42-" + s + ".json")) for s in "abcdefgh"]),
                         self.receipt["pr"])
        times = study.timings()
        self.assertEqual(times, read(ROOT / "timings.json"))
        for host in times.values():
            self.assertEqual((host["jobs"], host["pairs"]), (430, 24))
            for label, count in (("all", 430), ("solvedBoth", 285), ("other", 145)):
                group = host["groups"][label]
                self.assertEqual(group["count"], count)
                for mode in ("cold", "repeat"):
                    self.assertEqual("medianNewOverOld" in group[mode], label == "solvedBoth")
