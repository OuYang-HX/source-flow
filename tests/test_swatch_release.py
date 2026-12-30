"""Validate the publication against all three independent captures."""
from hashlib import sha256
import unittest

from evaluation.quality import (assertion_study, branch_study, graph_study, nest_study, palette_study,
                                isolation_study, brush_study, pending_study, tiles_study, chalk_study, picks_study, swatch_study as study,
                                scaling, stable_study, transfer_study, visit_study)
from evaluation.quality.replay import _json
from evaluation.quality.scaling import read, digest

ROOT = study.ROOT
RECEIPT = "87f35a078bc3725dc790a4b533c7f85b44135c037c534344b8e6c708f9eafd93"


class SwatchReleaseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.packet = read(ROOT / "verification55.json")

    def test_inventory(self):
        self.assertEqual(digest(ROOT / "verification55.json"), RECEIPT)
        for name, key in self.packet["experiments"].items():
            self.assertEqual(digest(scaling.HERE.parents[1] / name), key, name)
        self.assertEqual(self.packet["engineTree"], "5eeff18f3951c9707a05db262bd704cfc34faa6a")
        self.assertEqual(self.packet["pilot"], "06cb5f7c12ee3514360daf53a2175e0b9f488ccb")
        stage = self.packet["stage"]
        self.assertEqual([row["os"] for row in stage["platforms"]], ["Linux", "Linux", "Windows"])
        self.assertEqual((stage["testsRun"], stage["success"], stage["skipped"]), (3387, True, 0))
        self.assertEqual(stage["currentEngineSha256"], study.ENGINE)
        self.assertEqual(stage["tree"], "290570cda3d9f6283d554b99316b6d523de10a80")
        self.assertEqual(self.packet["previousTree"], "9f426167ecd706aedb9e7ff0b68f9f3fa6547564")
        self.assertEqual(self.packet["timings"], digest(ROOT / "timings.json"))
        self.assertEqual(scaling.benchmark_times([read(ROOT / f"pr55-{key}.json") for key in "abcdefgh"]),
                         self.packet["pr"])
        self.assertEqual(self.packet["pr"], read(ROOT / "incremental.json"))

    def test_previous_observations_and_locations(self):
        diff = read(ROOT / "prior55.json")
        self.assertEqual((diff["before"], diff["after"]), (picks_study.ENGINE, study.ENGINE))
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
        checks = dict(read(picks_study.ROOT / "checks.json"), engine=study.ENGINE)
        self.assertEqual(self.packet["matchingHashes"]["hash54"], sha256(_json(checks)).hexdigest())
        self.assertEqual(self.packet["matchingHashes"]["hash55"], digest(ROOT / "checks.json"))

    def test_all_measurements(self):
        timings = study.timings()
        self.assertEqual(_json(timings), (ROOT / "timings.json").read_bytes())
        for report in timings.values():
            self.assertEqual((report["jobs"], report["pairs"]), (182, 24))
            for key in ("cold", "repeat"):
                self.assertEqual(len(report["groups"]["all"][key]["afterOverBefore"]), 24)

    def test_answers_and_guards(self):
        report = study.observations()
        board = report["primary"]
        self.assertEqual(board["links"], dict(solvedWithClasses=72, fields=171))
        overall = board["overall"]
        self.assertEqual(overall["arms"]["before"]["cases"]["unresolved"], 72)
        after = overall["arms"]["after"]
        self.assertEqual((after["cases"]["exact"], after["protection_pass"]), (72, 12))
        self.assertEqual([v["exact"] for v in after["rows"].values()], [225, 225])
        self.assertEqual(overall["queues"]["after"], dict(TP=68, FP=0, TN=4, FN=0, sent=68))
        self.assertEqual(overall["regressions"], 0)
        public = report["public"]
        self.assertEqual(public["links"], dict(solvedWithClasses=8, fields=8))
        self.assertFalse(any(public["regressions"].values()))
        self.assertEqual(public["sites"]["transitions"], {
            "unknown/unknown": 62, "unknown/retain": 4, "unknown/exclude": 4,
            "retain/retain": 14, "exclude/exclude": 14})
        self.assertFalse(public["sites"]["changed"] or public["sites"]["lost"])
        for side, fp, unknown in (("before", 46, 66), ("after", 42, 58)):
            arm = public[side]["finite_assertions"]
            self.assertEqual(arm["methodsWithUnknown"], unknown)
            for strategy in ("direct", "fallback"):
                overall = arm[strategy]["overall"]
                self.assertEqual((overall["methods"], overall["baseline"]["sites"]), (94, 98))
                v = overall["combined"]
                self.assertEqual((v["tp"], v["fn"], v["fp"], v["tn"]), (34, 0, fp, 60 - fp))

    def test_selector_and_control(self):
        old, new = (read(ROOT / (name + ".json")) for name in ("controls", "checks"))
        self.assertEqual((old["engine"], new["engine"]), (study.PRIOR, study.ENGINE))
        self.assertEqual(old["rule"], new["rule"])
        self.assertEqual(new["rule"], digest(scaling.HERE / "assertions" / "java.yml"))
        self.assertEqual((old["raw"], old["legacy"], new["legacy"]), (study.LEGACY,) * 3)
        self.assertEqual((new["observations"], new["raw"]), (study.SCORES, study.RAW))
        self.assertEqual({h: s["pairs"] for h, s in study.reads().items()},
                         {h: 12 for h in study.HOSTS})
