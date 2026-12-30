"""Recompute scores and pair summaries from the unfiltered archived observations."""
from hashlib import sha256
from pathlib import Path
import tempfile
import unittest

from evaluation.quality import (assertion_study, branch_study, graph_study, prepared_study,
                                scaling, stable_study, transfer_study, visit_study as study)
from evaluation.quality.replay import _json
from evaluation.quality.scaling import digest, read

ROOT = study.ROOT
RECEIPT = "98eb1958f45b71fa020c0d5261aebb9a2b55eef4e26918daafa3a16b129f4b81"


class VisitReleaseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.packet = read(ROOT / "verification46.json")

    def test_inventory(self):
        self.assertEqual(digest(ROOT / "verification46.json"), RECEIPT)
        for name, key in self.packet["experiments"].items():
            self.assertEqual(digest(scaling.HERE.parents[1] / name), key, name)
        self.assertEqual(self.packet["engineTree"], "6776781d7258aac7c47804697f68f33b5e937bc0")
        stage = self.packet["stage"]
        self.assertEqual([row["os"] for row in stage["platforms"]], ["Linux", "Linux", "Windows"])
        self.assertEqual((stage["testsRun"], stage["success"], stage["skipped"]), (3112, True, 0))
        self.assertEqual(stage["currentEngineSha256"], study.ENGINE)
        self.assertEqual(stage["tree"], "886195db4dcca7472e0cb3ada52de76d485fa841")
        self.assertEqual(self.packet["visits"], dict(answers=study.RAW, engine=study.ENGINE,
                         observations=study.OBSERVATIONS, groups=study.GROUPS,
                         workload=study.ANSWERS, jobs=study.WORK))

    def test_visit_and_protection_denominators(self):
        result = study.evidence()
        self.assertEqual((result["sites"], result["targets"]), (184, 124))
        self.assertEqual((result["laterRows"], result["laterCases"]), (75, 24))
        scores = result["scores"]
        self.assertEqual((scores["errors"], scores["unknowns"]), ([], []))
        overall = scores["overall"]
        for name, n in (("cases", 120), ("rows", 744)):
            self.assertEqual(overall[name], dict(total=n, correct=n, wrong=0, unknown=0))
        self.assertEqual(overall["modes"], dict(enabled=overall["rows"], disabled=overall["rows"]))
        # The first two controls are valid inputs under the pre-existing eight-step cap.
        # Preserve these failures against the original registered expectation.
        self.assertEqual([r["passed"] for r in scores["controls"]], [False, False, True, True])
        self.assertEqual([r["reason"] for r in scores["controls"]],
                         ["solved", "solved", "unsupported", "unsupported"])

    def test_pair_summaries_and_default_path(self):
        tables = study.timings()
        self.assertEqual(tables, read(ROOT / "timings.json"))
        for host in study.HOSTS:
            for label, engine in study.VERSIONS.items():
                summary = tables[host][label]
                self.assertEqual((summary["jobs"], summary["pairs"]), (358, 24))
                self.assertEqual(summary["engineSha256"], {"old": study.BASE, "new": engine})
                self.assertEqual(summary["groups"]["all"]["count"], 358)
        self.assertEqual(scaling.benchmark_times([read(ROOT / f"pr46-{k}.json") for k in "abcdefgh"]),
                         self.packet["pr"])

    def test_corrupted_or_misordered_timings(self):
        raw = read(ROOT / "linux-a-rotate.json")
        raw["rows"][2]["offset"] = 0
        raw.pop("checksum")
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "record"
            for key in ("0" * 64, study.cost._digest(raw)):
                f.write_bytes(study.cost._compact(dict(raw, checksum=key)))
                with self.assertRaisesRegex(ValueError, "timing checksum|rotation"):
                    study._offline(f, "rotate", [None] * 358, {}, {0: study.ANSWERS})

    def test_archived_predictions(self):
        diff = read(ROOT / "prior46.json")
        self.assertEqual((diff["before"], diff["after"]), (prepared_study.ENGINE, study.ENGINE))
        self.assertEqual(sum(map(len, diff["evidence"].values())), 323)
        self.assertFalse(any(v["changes"] for v in diff["calls"].values()))
        self.assertFalse(any(v["changed"] for v in diff["sites"].values()))
        for tag, module in (("39", transfer_study), ("40", graph_study), ("41", assertion_study),
                            ("42", stable_study), ("43", branch_study)):
            for name, sha in self.packet["protected"][tag].items():
                if name == "summary.json":
                    original = read(module.ROOT / name)
                    original["engineSha256"] = study.ENGINE
                    self.assertEqual(sha256(_json(original)).hexdigest(), sha)
                else:
                    self.assertEqual(digest(module.ROOT / name), sha)
