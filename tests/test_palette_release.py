"""Check the three independent runs and the PR comparison against published data."""
from hashlib import sha256
import unittest

from evaluation.quality import (assertion_study, branch_study, graph_study, nest_study, palette_study as study,
                                scaling, stable_study, transfer_study, visit_study)
from evaluation.quality.replay import _json
from evaluation.quality.scaling import read, digest

ROOT = study.ROOT
RECEIPT = "a420ccff0cf8a442e48fae1e3040902ea34c5e340cd333ef3584b8e5c07d5aa3"


class PaletteReleaseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.packet = read(ROOT / "verification48.json")

    def test_inventory(self):
        self.assertEqual(digest(ROOT / "verification48.json"), RECEIPT)
        for name, key in self.packet["experiments"].items():
            self.assertEqual(digest(scaling.HERE.parents[1] / name), key, name)
        self.assertEqual(self.packet["engineTree"], "b1995d2a89e693a6b9e04980e497f807d33ed8cf")
        self.assertEqual(self.packet["lockTree"], "cb5558aca8b608eb392a242348f64a9823339b29")
        stage = self.packet["stage"]
        self.assertEqual([row["os"] for row in stage["platforms"]], ["Linux", "Linux", "Windows"])
        self.assertEqual((stage["testsRun"], stage["success"], stage["skipped"]), (3196, True, 0))
        self.assertEqual(stage["currentEngineSha256"], study.ENGINE)
        self.assertEqual(stage["tree"], "27e36e4495a443aad4aa79626c19734106df73bd")
        self.assertEqual(self.packet["checks"], read(ROOT / "checks.json"))
        self.assertEqual(self.packet["matchingHashes"]["hash48"], digest(ROOT / "checks.json"))
        self.assertEqual(scaling.benchmark_times([read(ROOT / f"pr48-{k}.json") for k in "abcdefgh"]),
                         self.packet["pr"])

    def test_previous_observations_and_locations(self):
        diff = read(ROOT / "prior48.json")
        self.assertEqual((diff["before"], diff["after"]), (nest_study.ENGINE, study.ENGINE))
        self.assertEqual(sum(map(len, diff["evidence"].values())), 323)
        self.assertFalse(any(v["changes"] for v in diff["calls"].values()))
        self.assertFalse(any(v["changed"] for v in diff["sites"].values()))
        old = read(visit_study.ROOT / "verification46.json")["visits"]
        self.assertEqual(self.packet["matchingHashes"]["hash-visits"],
                         sha256(_json(dict(old, engine=study.ENGINE))).hexdigest())
        self.assertEqual(read(ROOT / "old.json"),
                         dict(engine=nest_study.ENGINE, legacy=study.LEGACY))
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
