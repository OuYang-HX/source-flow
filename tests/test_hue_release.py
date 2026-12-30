"""Validate the publication against all three independent captures."""
from hashlib import sha256
import unittest

from evaluation.quality import (assertion_study, branch_study, graph_study, nest_study, palette_study,
                                isolation_study, brush_study, pending_study, tiles_study, chalk_study, picks_study, swatch_study, pair_study, badge_study, reuse_study, axis_study, gouache_study, pigment_study, number_study, wire_study, tint_study, ruler_study, pastel_study, glaze_study, hue_study as study,
                                scaling, stable_study, transfer_study, visit_study)
from evaluation.quality.replay import _json
from evaluation.quality.scaling import read, digest

ROOT = study.ROOT
RECEIPT = "acf830c2ac7716738dffe88359de708a6b8c6a7968d3e087c4a7b0f11dd3b195"


class HueReleaseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.packet = read(ROOT / "verification68.json")

    def test_inventory(self):
        self.assertEqual(digest(ROOT / "verification68.json"), RECEIPT)
        for name, key in self.packet["experiments"].items():
            self.assertEqual(digest(scaling.HERE.parents[1] / name), key, name)
        self.assertEqual(self.packet["engineTree"], "5097722d0ed2ba5865988e2dec035ee3c8867ebe")
        self.assertEqual(self.packet["pilot"], "49abb543ae216c8baa61523c9fcf9c5fa5a2f0d8")
        stage = self.packet["stage"]
        self.assertEqual([row["os"] for row in stage["platforms"]], ["Linux", "Linux", "Windows"])
        self.assertEqual((stage["testsRun"], stage["success"], stage["skipped"]), (3648, True, 0))
        self.assertEqual(stage["currentEngineSha256"], study.ENGINE)
        self.assertEqual(stage["tree"], "49abb543ae216c8baa61523c9fcf9c5fa5a2f0d8")
        self.assertEqual(self.packet["previousTree"], "f159abbb2a122572265d7c51d0bcd87b55894f1b")
        self.assertEqual(self.packet["timings"], digest(ROOT / "timings.json"))
        self.assertEqual(scaling.benchmark_times([read(ROOT / f"pr68-{key}.json") for key in "abcdefgh"]),
                         self.packet["pr"])
        self.assertEqual(self.packet["pr"], read(ROOT / "incremental.json"))

    def test_previous_observations_and_locations(self):
        diff = read(ROOT / "prior68.json")
        self.assertEqual((diff["before"], diff["after"]), (glaze_study.ENGINE, study.ENGINE))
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
        checks = dict(read(pigment_study.ROOT / "checks.json"), engine=study.ENGINE)
        self.assertEqual(self.packet["matchingHashes"]["hash61"], sha256(_json(checks)).hexdigest())
        checks = dict(read(number_study.ROOT / "checks.json"), engine=study.ENGINE)
        self.assertEqual(self.packet["matchingHashes"]["hash62"], sha256(_json(checks)).hexdigest())
        checks = dict(read(wire_study.ROOT / "checks.json"), engine=study.ENGINE)
        self.assertEqual(self.packet["matchingHashes"]["hash63"], sha256(_json(checks)).hexdigest())
        checks = dict(read(tint_study.ROOT / "checks.json"), engine=study.ENGINE)
        self.assertEqual(self.packet["matchingHashes"]["hash64"], sha256(_json(checks)).hexdigest())
        checks = dict(read(ruler_study.ROOT / "checks.json"), engine=study.ENGINE)
        self.assertEqual(self.packet["matchingHashes"]["hash65"], sha256(_json(checks)).hexdigest())
        checks = dict(read(pastel_study.ROOT / "checks.json"), engine=study.ENGINE)
        self.assertEqual(self.packet["matchingHashes"]["hash66"], sha256(_json(checks)).hexdigest())
        checks = dict(read(glaze_study.ROOT / "checks.json"), engine=study.ENGINE)
        self.assertEqual(self.packet["matchingHashes"]["hash67"], sha256(_json(checks)).hexdigest())
        self.assertEqual(self.packet["matchingHashes"]["hash68"], digest(ROOT / "checks.json"))

    def test_all_measurements(self):
        costs = study.timings()
        self.assertEqual(_json(costs), (ROOT / "timings.json").read_bytes())
        self.assertEqual(set(costs), set(study.HOSTS))
        for report in costs.values():
            self.assertEqual(report["engines"], dict(before=study.PRIOR, after=study.ENGINE))
            self.assertEqual(report["pairs"], dict(ns=12, peakBytes=4))
            items = report["groups"]
            keys = {"single/1", "six/6", "distinct/192", "repeated/192", "overflow/192", "mixed/192"}
            self.assertEqual(set(items), keys)
            self.assertEqual(set(report["outputs"]), keys)
            self.assertTrue(all(len(v) == 64 for v in report["outputs"].values()))
            for group in items.values():
                for field, count in report["pairs"].items():
                    for phase in ("first", "repeat"):
                        self.assertEqual(len(group[field][phase]["pairedRatios"]), count)

    def test_answers_and_guards(self):
        cases = study.observations()
        self.assertEqual(cases, pending_study.observations())
        self.assertEqual((cases["cases"], cases["statsCases"]), (264, 264))
        self.assertEqual((cases["fullItems"], cases["pendingItems"]), (552, 420))
        self.assertEqual((cases["emptyCases"], cases["splitCases"], cases["boundedPages"]), (66, 198, 462))
        self.assertEqual(read(ROOT / "checks.json"), dict(engine=study.ENGINE, panels=cases))
