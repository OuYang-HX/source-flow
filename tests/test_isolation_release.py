"""Check the three independent runs and the PR comparison against published data."""
from hashlib import sha256
import unittest

from evaluation.quality import (assertion_study, branch_study, graph_study, nest_study, palette_study,
                                isolation_study as study,
                                scaling, stable_study, transfer_study, visit_study)
from evaluation.quality.replay import _json
from evaluation.quality.scaling import read, digest

ROOT = study.ROOT
RECEIPT = "8f7eff77ae558e3c2462646c44003e07eb29b67dc96563c17fce052fd93530f0"


class IsolationReleaseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.packet = read(ROOT / "verification49.json")

    def test_inventory(self):
        self.assertEqual(digest(ROOT / "verification49.json"), RECEIPT)
        for name, key in self.packet["experiments"].items():
            self.assertEqual(digest(scaling.HERE.parents[1] / name), key, name)
        self.assertEqual(self.packet["engineTree"], "dd499f6d58ac4d3ed8a9f9045f64ef48eb941e0c")
        self.assertEqual(self.packet["memoryTree"], "d25332cee71f2a6f21e3b904cffe913663557895")
        stage = self.packet["stage"]
        self.assertEqual([row["os"] for row in stage["platforms"]], ["Linux", "Linux", "Windows"])
        self.assertEqual((stage["testsRun"], stage["success"], stage["skipped"]), (3224, True, 0))
        self.assertEqual(stage["currentEngineSha256"], study.ENGINE)
        self.assertEqual(stage["tree"], "69d5f0104aae7c2701e389a9eb305ec79a249da3")
        self.assertEqual(self.packet["checks"], read(ROOT / "checks.json"))
        self.assertEqual(self.packet["candidates"], {k: list(v) for k, v in study.HISTORY.items()})
        self.assertEqual(study.incremental(), self.packet["pr"])
        self.assertEqual(self.packet["pr"], read(ROOT / "incremental.json"))

    def test_previous_observations_and_locations(self):
        diff = read(ROOT / "prior49.json")
        self.assertEqual((diff["before"], diff["after"]), (palette_study.ENGINE, study.ENGINE))
        self.assertEqual(sum(map(len, diff["evidence"].values())), 323)
        self.assertFalse(any(v["changes"] for v in diff["calls"].values()))
        self.assertFalse(any(v["changed"] for v in diff["sites"].values()))
        old = read(visit_study.ROOT / "verification46.json")["visits"]
        self.assertEqual(self.packet["matchingHashes"]["hash-visits"],
                         sha256(_json(dict(old, engine=study.ENGINE))).hexdigest())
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

    def test_pr_outcomes_and_cross_revision_inventory(self):
        scored = study.observations()
        self.assertEqual([scored[a]["isolated"] for a in ("old", "new")], [0, 11])
        self.assertEqual(scored["new"]["dropped"], [])
        self.assertEqual(scored["old"]["changes"], scored["new"]["changes"])
        self.assertEqual(len(scored["new"]["changes"]), 6)
        for mode in ("syntax", "syntax,calls", "state"):
            with self.subTest(mode=mode):
                old, new = (scored[a]["groups"][mode] for a in ("old", "new"))
                self.assertEqual(old, dict(cases=66, changed=33, held=33, same=33, queued=33, extra=33))
                self.assertEqual(new, dict(old, queued=0, extra=0) if mode == "syntax" else old)

    def test_reject_missing_outputs_and_disagreement(self):
        packet = study.raw()
        engines = self.packet["checks"]["engines"]
        report = packet["new"]["records"][0]
        value = report["factsSha256"]
        report["factsSha256"] = "0" * 64
        with self.assertRaises(ValueError):
            study.panel.compare(**packet, engines=engines)
        report["factsSha256"] = value
        report["rows"][0]["sides"].pop()
        with self.assertRaises(ValueError):
            study.panel.compare(**packet, engines=engines)

    def test_all_candidates_and_trials(self):
        self.assertEqual(study.timings(), read(ROOT / "timings.json"))
        self.assertEqual(study.memory(), read(ROOT / "memory.json"))
