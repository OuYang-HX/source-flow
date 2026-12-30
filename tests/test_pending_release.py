"""Check the three independent runs and the PR comparison against published data."""
from hashlib import sha256
import unittest

from evaluation.quality import (assertion_study, branch_study, graph_study, nest_study, palette_study,
                                isolation_study, brush_study, pending_study as study,
                                scaling, stable_study, transfer_study, visit_study)
from evaluation.quality.replay import _json
from evaluation.quality.scaling import read, digest

ROOT = study.ROOT
RECEIPT = "ec2d0aab4694ef409a2a15174dfc496fcf212c7dea9b8af278b75fed37f31de7"


class PendingReleaseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.packet = read(ROOT / "verification51.json")

    def test_inventory(self):
        self.assertEqual(digest(ROOT / "verification51.json"), RECEIPT)
        for name, key in self.packet["experiments"].items():
            self.assertEqual(digest(scaling.HERE.parents[1] / name), key, name)
        self.assertEqual(self.packet["engineTree"], "db44205b6736d266529ebd4772395e0144c977a0")
        self.assertEqual(self.packet["pilot"], "cecfad8cdfd6a3406d269fedcfd2924294ce6459")
        stage = self.packet["stage"]
        self.assertEqual([row["os"] for row in stage["platforms"]], ["Linux", "Linux", "Windows"])
        self.assertEqual((stage["testsRun"], stage["success"], stage["skipped"]), (3289, True, 0))
        self.assertEqual(stage["currentEngineSha256"], study.ENGINE)
        self.assertEqual(stage["tree"], "1b9bd61ab70ee7b0692f367d17547732dac6d904")
        self.assertEqual(self.packet["panels"], study.observations())
        self.assertEqual(self.packet["timings"], study.TIMES)
        self.assertEqual(study.incremental(), self.packet["pr"])
        self.assertEqual(self.packet["pr"], read(ROOT / "incremental.json"))

    def test_previous_observations_and_locations(self):
        diff = read(ROOT / "prior51.json")
        self.assertEqual((diff["before"], diff["after"]), (brush_study.ENGINE, study.ENGINE))
        self.assertEqual(sum(map(len, diff["evidence"].values())), 323)
        self.assertFalse(any(v["changes"] for v in diff["calls"].values()))
        self.assertFalse(any(v["changed"] for v in diff["sites"].values()))
        old = read(visit_study.ROOT / "verification46.json")["visits"]
        self.assertEqual(self.packet["matchingHashes"]["hash-visits"],
                         sha256(_json(dict(old, engine=study.ENGINE))).hexdigest())
        current = dict(samples=isolation_study.PANEL, engine=study.ENGINE,
                       comparison=read(isolation_study.ROOT / "checks.json")["comparison"])
        self.assertEqual(self.packet["matchingHashes"]["hash49"], sha256(_json(current)).hexdigest())
        last = dict(engine=study.ENGINE, observations={k: v[4] for k, v in brush_study.HISTORY.items()},
                    answers={k: v[3] for k, v in brush_study.HISTORY.items()})
        self.assertEqual(self.packet["matchingHashes"]["hash50"], sha256(_json(last)).hexdigest())
        old_palette = read(palette_study.ROOT / "checks.json")
        self.assertEqual(self.packet["matchingHashes"]["hash48"],
                         sha256(_json(dict(old_palette, engine=study.ENGINE))).hexdigest())
        previous = read(nest_study.ROOT / "checks.json")
        self.assertEqual(self.packet["matchingHashes"]["hash47"],
                         sha256(_json(dict(previous, engine=study.ENGINE))).hexdigest())
        for tag, module in (("39", transfer_study), ("40", graph_study), ("41", assertion_study),
                            ("42", stable_study), ("43", branch_study)):
            for name, sha in self.packet["protected"][tag].items():
                if name == "summary.json":
                    original = read(module.ROOT / name)
                    original["engineSha256"] = study.ENGINE
                    self.assertEqual(sha256(_json(original)).hexdigest(), sha)
                else:
                    self.assertEqual(digest(module.ROOT / name), sha)

    def test_actual_api_against_projected_control(self):
        panel = study.observations(rerun=True)
        self.assertEqual([panel[k] for k in ("cases", "fullItems", "pendingItems", "emptyCases",
                                             "splitCases", "boundedPages", "statsCases")],
                         [264, 552, 420, 66, 198, 462, 264])

    def test_all_measurements(self):
        for report in study.timings().values():
            self.assertEqual(report["pairs"], dict(ns=12, peakBytes=4))
            for mode in ("distinct", "repeated"):
                counts = []
                for n in (0, 1, 512):
                    group = report["groups"][f"{mode}/512/{n}"]
                    counts.append(group["needsReview"])
                    self.assertEqual(len(group["pages"]), 5 if n == 512 else 1)
                    self.assertEqual(len(group["ns"]["pairedRatios"]), 12)
                    self.assertEqual(len(group["peakBytes"]["pairedRatios"]), 4)
                self.assertEqual(counts, [0, 1 if mode == "distinct" else 4, 512])
