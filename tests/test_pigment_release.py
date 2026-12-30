"""Validate the publication against all three independent captures."""
from hashlib import sha256
import unittest

from evaluation.quality import (assertion_study, branch_study, graph_study, nest_study, palette_study,
                                isolation_study, brush_study, pending_study, tiles_study, chalk_study, picks_study, swatch_study, pair_study, badge_study, reuse_study, axis_study, gouache_study, pigment_study as study,
                                scaling, stable_study, transfer_study, visit_study)
from evaluation.quality.replay import _json
from evaluation.quality.scaling import read, digest

ROOT = study.ROOT
RECEIPT = "3ed7fbbf21986c2c9597c7b7347384ebb73bcb8f6e867f3b4d1026c2d1b46502"


class PigmentReleaseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.packet = read(ROOT / "verification61.json")

    def test_inventory(self):
        self.assertEqual(digest(ROOT / "verification61.json"), RECEIPT)
        for name, key in self.packet["experiments"].items():
            self.assertEqual(digest(scaling.HERE.parents[1] / name), key, name)
        self.assertEqual(self.packet["engineTree"], "321b313beb33c6d05fabfecec7f8b5161c50ab40")
        self.assertEqual(self.packet["pilot"], "8995681c25dc97aef8303ebc31e59763a770d6d3")
        stage = self.packet["stage"]
        self.assertEqual([row["os"] for row in stage["platforms"]], ["Linux", "Linux", "Windows"])
        self.assertEqual((stage["testsRun"], stage["success"], stage["skipped"]), (3507, True, 0))
        self.assertEqual(stage["currentEngineSha256"], study.ENGINE)
        self.assertEqual(stage["tree"], "3bed9a2ef1ab0b6fd4c42c4f5aebd01ad901c213")
        self.assertEqual(self.packet["previousTree"], "b4bbcc6a492024cf1c1d51e1acb62460034ca8ce")
        self.assertEqual(self.packet["timings"], digest(ROOT / "timings.json"))
        self.assertEqual(scaling.benchmark_times([read(ROOT / f"pr61-{key}.json") for key in "abcdefgh"]),
                         self.packet["pr"])
        self.assertEqual(self.packet["pr"], read(ROOT / "incremental.json"))

    def test_previous_observations_and_locations(self):
        diff = read(ROOT / "prior61.json")
        self.assertEqual((diff["before"], diff["after"]), (gouache_study.ENGINE, study.ENGINE))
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
        checks = dict(read(swatch_study.ROOT / "checks.json"), engine=study.ENGINE)
        self.assertEqual(self.packet["matchingHashes"]["hash55"], sha256(_json(checks)).hexdigest())
        checks = dict(read(pair_study.ROOT / "checks.json"), engine=study.ENGINE)
        self.assertEqual(self.packet["matchingHashes"]["hash56"], sha256(_json(checks)).hexdigest())
        checks = dict(read(badge_study.ROOT / "checks.json"), engine=study.ENGINE)
        self.assertEqual(self.packet["matchingHashes"]["hash57"], sha256(_json(checks)).hexdigest())
        checks = dict(read(reuse_study.ROOT / "checks.json"), engine=study.ENGINE)
        self.assertEqual(self.packet["matchingHashes"]["hash58"], sha256(_json(checks)).hexdigest())
        checks = dict(read(axis_study.ROOT / "checks.json"), engine=study.ENGINE)
        self.assertEqual(self.packet["matchingHashes"]["hash59"], sha256(_json(checks)).hexdigest())
        checks = dict(read(gouache_study.ROOT / "checks.json"), engine=study.ENGINE)
        self.assertEqual(self.packet["matchingHashes"]["hash60"], sha256(_json(checks)).hexdigest())
        self.assertEqual(self.packet["matchingHashes"]["hash61"], digest(ROOT / "checks.json"))

    def test_all_measurements(self):
        timings = study.timings()
        self.assertEqual(_json(timings), (ROOT / "timings.json").read_bytes())
        for report in timings.values():
            self.assertEqual((report["jobs"], report["pairs"]), (210, 24))
            for key in ("cold", "repeat"):
                self.assertEqual(len(report["groups"]["all"][key]["afterOverBefore"]), 24)

    def test_selector_and_control(self):
        old, new = (read(ROOT / (name + ".json")) for name in ("controls", "checks"))
        self.assertEqual((old["engine"], new["engine"]), (study.PRIOR, study.ENGINE))
        self.assertEqual(old["rule"], new["rule"])
        probe = study.study
        self.assertEqual(new["rule"], digest(probe.HERE / "assertions" / "java.yml"))
        self.assertEqual((old["raw"], old["legacy"], new["legacy"]), (study.LEGACY,) * 3)
        self.assertEqual((new["observations"], new["raw"]), (study.SCORES, study.RAW))

    def test_answers_and_guards(self):
        panel = study.observations()["primary"]
        counts = panel["overall"]
        self.assertEqual(panel["helpers"], dict(positions=96, declarations=141))
        self.assertEqual(counts["regressions"], 0)
        self.assertEqual(counts["queues"]["syntax"], counts["queues"]["before"])
        self.assertEqual(counts["queues"]["before"], dict(TP=55, FP=41, TN=0, FN=0, sent=96))
        self.assertEqual(counts["queues"]["after"], dict(TP=55, FP=0, TN=41, FN=0, sent=55))
        for key, exact in (("before", 0), ("after", 96)):
            result = counts["arms"][key]
            self.assertEqual((result["protection_pass"], result["protection_fail"]), (16, 0))
            self.assertEqual(result["cases"], dict(exact=exact, wrong=0, unresolved=96-exact, unlocated=0))
            for mode in ("enabled", "disabled"):
                solved = 360 if exact else 0
                self.assertEqual(result["rows"][mode],
                                 dict(exact=solved, wrong=0, unresolved=360-solved, unlocated=0))

    def test_old_public_positions_are_still_a_separate_regression_cohort(self):
        raw = study.observations()["public"]
        self.assertEqual(raw["helpers"], dict(positions=0, declarations=0))
        self.assertEqual(raw["sites"]["positions"], 98)
        self.assertEqual(raw["sites"]["transitions"],
                         {"exclude/exclude": 18, "retain/retain": 18, "unknown/unknown": 62})
        self.assertEqual(raw["sites"]["changed"], [])
        self.assertEqual(raw["sites"]["lost"], [])
        self.assertEqual(raw["regressions"], {"combined": [], "finite_assertions": []})
        for arm in ("before", "after"):
            report = raw[arm]["combined"]["direct"]["byCwe"]["617"]
            self.assertEqual((report["methods"], report["positives"], report["negatives"]), (94, 34, 60))
            self.assertEqual([report["combined"][key] for key in ("tp", "fp", "tn", "fn", "reviews")],
                             [34, 42, 18, 0, 76])
