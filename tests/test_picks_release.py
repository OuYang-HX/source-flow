"""Validate the publication against all three independent captures."""
from hashlib import sha256
import unittest

from evaluation.quality import (assertion_study, branch_study, graph_study, nest_study, palette_study,
                                isolation_study, brush_study, pending_study, tiles_study, chalk_study, picks_study as study,
                                scaling, stable_study, transfer_study, visit_study)
from evaluation.quality.replay import _json
from evaluation.quality.scaling import read, digest

ROOT = study.ROOT
RECEIPT = "fcd9226196253627c94f52fffba2e849ccaa75eafac1397d9c72621a4e67b113"


class PicksReleaseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.packet = read(ROOT / "verification54.json")

    def test_inventory(self):
        self.assertEqual(digest(ROOT / "verification54.json"), RECEIPT)
        for name, key in self.packet["experiments"].items():
            self.assertEqual(digest(scaling.HERE.parents[1] / name), key, name)
        self.assertEqual(self.packet["engineTree"], "18c665e0646310973da5b1b1d6b4a3cc65c70155")
        self.assertEqual(self.packet["pilot"], "ba79c6b5e43206f9ddec1048adbd7cb4b825062e")
        stage = self.packet["stage"]
        self.assertEqual([row["os"] for row in stage["platforms"]], ["Linux", "Linux", "Windows"])
        self.assertEqual((stage["testsRun"], stage["success"], stage["skipped"]), (3366, True, 0))
        self.assertEqual(stage["currentEngineSha256"], study.ENGINE)
        self.assertEqual(stage["tree"], "d1432f1575dad810a261384c556ed8db9bf498c7")
        self.assertEqual(self.packet["previousTree"], "d46663e9cb48a8347a21ab5edd52c2ff78b9ef7a")
        self.assertEqual(self.packet["timings"], digest(ROOT / "timings.json"))
        self.assertEqual(scaling.benchmark_times([read(ROOT / f"pr54-{key}.json") for key in "abcdefgh"]),
                         self.packet["pr"])
        self.assertEqual(self.packet["pr"], read(ROOT / "incremental.json"))

    def test_previous_observations_and_locations(self):
        diff = read(ROOT / "prior54.json")
        self.assertEqual((diff["before"], diff["after"]), (chalk_study.ENGINE, study.ENGINE))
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

        panels = dict(engine=study.ENGINE, panels=pending_study.observations())
        self.assertEqual(self.packet["matchingHashes"]["hash51"], sha256(_json(panels)).hexdigest())
        checks = dict(read(tiles_study.ROOT / "checks.json"), engine=study.ENGINE)
        self.assertEqual(self.packet["matchingHashes"]["hash52"], sha256(_json(checks)).hexdigest())
        checks = dict(read(chalk_study.ROOT / "checks.json"), engine=study.ENGINE)
        self.assertEqual(self.packet["matchingHashes"]["hash53"], sha256(_json(checks)).hexdigest())
        self.assertEqual(self.packet["matchingHashes"]["hash54"], digest(ROOT / "checks.json"))

    def test_all_measurements(self):
        timings = study.timings()
        self.assertEqual(_json(timings), (ROOT / "timings.json").read_bytes())
        for report in timings.values():
            self.assertEqual((report["jobs"], report["pairs"]), (240, 24))
            for key in ("cold", "repeat"):
                self.assertEqual(len(report["groups"]["all"][key]["afterOverBefore"]), 24)

    def test_answers_and_guards(self):
        report = study.observations()
        self.assertEqual((report["positions"], report["targets"]), (480, 240))
        board = report["total"]
        self.assertEqual(board["regular"]["before"]["unknown"], 216)
        self.assertEqual(board["regular"]["after"]["exact"], 216)
        self.assertFalse(board["regressedIds"] or board["newErrorIds"])
        self.assertEqual(board["protection"]["after"]["passed"], 24)
        for arm in ("raw", "before"):
            self.assertEqual(board["queues"][arm], dict(TP=144, FP=72, TN=0, FN=0))
        self.assertEqual(board["queues"]["after"], dict(TP=144, FP=0, TN=72, FN=0))
        self.assertEqual(report["byLanguage"].keys(), study.study.LANGUAGES)
        for sub in report["byLanguage"].values():
            self.assertEqual(sub["protection"]["after"]["passed"], 4)
            for name in ("may", "must", "distinct"):
                self.assertEqual(sub["regular"]["after"]["confusion"][name][name], 12)

    def test_selector_and_control(self):
        old, new = (read(ROOT / (name + ".json")) for name in ("controls", "checks"))
        self.assertEqual(old["engine"], study.PRIOR)
        self.assertEqual(new["engine"], study.ENGINE)
        self.assertEqual(old["rules"], new["rules"])
        self.assertEqual(new["rules"], {lang: digest(scaling.HERE / "boolean_locator" / (lang + ".yml"))
                                        for lang in study.study.LANGUAGES})
        self.assertEqual((old["raw"], old["legacy"], new["legacy"]), (study.LEGACY,) * 3)
        self.assertEqual((new["observations"], new["raw"]), (study.SCORES, study.RAW))
