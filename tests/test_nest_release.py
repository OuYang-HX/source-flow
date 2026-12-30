"""Check the three independent runs and the PR comparison against published data."""
from hashlib import sha256
import unittest

from evaluation.quality import (assertion_study, branch_study, graph_study, nest_study as study,
                                scaling, stable_study, transfer_study, visit_study)
from evaluation.quality.replay import _json
from evaluation.quality.scaling import read, digest

ROOT = study.ROOT
RECEIPT = "85a308f8a62566898153229019572f0712f68659d2d2128e9e1a34f823788b13"


class NestReleaseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.packet = read(ROOT / "verification47.json")

    def test_inventory(self):
        self.assertEqual(digest(ROOT / "verification47.json"), RECEIPT)
        for name, key in self.packet["experiments"].items():
            self.assertEqual(digest(scaling.HERE.parents[1] / name), key, name)
        self.assertEqual(self.packet["engineTree"], "21d8c28cee1ba457bbc4661835bd32305e7be05f")
        self.assertEqual(self.packet["lockTree"], "324ebad1d55578bece448d9e4ffd1594c9a11362")
        stage = self.packet["stage"]
        self.assertEqual([row["os"] for row in stage["platforms"]], ["Linux", "Linux", "Windows"])
        self.assertEqual((stage["testsRun"], stage["success"], stage["skipped"]), (3152, True, 0))
        self.assertEqual(stage["currentEngineSha256"], study.ENGINE)
        self.assertEqual(stage["tree"], "0ee0ba9ad2db2b7a3a61fac287f51589d92fc9cc")
        self.assertEqual(self.packet["checks"], read(ROOT / "checks.json"))
        self.assertEqual(self.packet["matchingHashes"]["hash47"], digest(ROOT / "checks.json"))
        self.assertEqual(scaling.benchmark_times([read(ROOT / f"pr47-{k}.json") for k in "abcdefgh"]),
                         self.packet["pr"])

    def test_previous_observations_and_locations(self):
        diff = read(ROOT / "prior47.json")
        self.assertEqual((diff["before"], diff["after"]), (visit_study.ENGINE, study.ENGINE))
        self.assertEqual(sum(map(len, diff["evidence"].values())), 323)
        self.assertFalse(any(v["changes"] for v in diff["calls"].values()))
        self.assertFalse(any(v["changed"] for v in diff["sites"].values()))
        old = read(visit_study.ROOT / "verification46.json")["visits"]
        self.assertEqual(self.packet["matchingHashes"]["hash-visits"],
                         sha256(_json(dict(old, engine=study.ENGINE))).hexdigest())
        for tag, module in (("39", transfer_study), ("40", graph_study), ("41", assertion_study),
                            ("42", stable_study), ("43", branch_study)):
            for name, sha in self.packet["protected"][tag].items():
                if name == "summary.json":
                    original = read(module.ROOT / name)
                    original["engineSha256"] = study.ENGINE
                    self.assertEqual(sha256(_json(original)).hexdigest(), sha)
                else:
                    self.assertEqual(digest(module.ROOT / name), sha)
