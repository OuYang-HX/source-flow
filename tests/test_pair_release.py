"""Validate the publication against all three independent captures."""
from hashlib import sha256
import unittest

from evaluation.quality import (assertion_study, branch_study, graph_study, nest_study, palette_study,
                                isolation_study, brush_study, pending_study, tiles_study, chalk_study, picks_study, swatch_study, pair_study as study,
                                scaling, stable_study, transfer_study, visit_study)
from evaluation.quality.replay import _json
from evaluation.quality.scaling import read, digest

ROOT = study.ROOT
RECEIPT = "fb6e1ece2347067d3bc8c85acde9c0b94f9010f0d0b1d43b1935d43d77a34e33"


class PairReleaseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.packet = read(ROOT / "verification56.json")

    def test_inventory(self):
        self.assertEqual(digest(ROOT / "verification56.json"), RECEIPT)
        for name, key in self.packet["experiments"].items():
            self.assertEqual(digest(scaling.HERE.parents[1] / name), key, name)
        self.assertEqual(self.packet["engineTree"], "8402fd31717704b9f9efcbd023b9d1b8ef9b8b55")
        self.assertEqual(self.packet["pilot"], "19e8b5565e35a5c0962c4ef0c3e41b412efce618")
        stage = self.packet["stage"]
        self.assertEqual([row["os"] for row in stage["platforms"]], ["Linux", "Linux", "Windows"])
        self.assertEqual((stage["testsRun"], stage["success"], stage["skipped"]), (3397, True, 0))
        self.assertEqual(stage["currentEngineSha256"], study.ENGINE)
        self.assertEqual(stage["tree"], "19e8b5565e35a5c0962c4ef0c3e41b412efce618")
        self.assertEqual(self.packet["previousTree"], "0d80d877c8ca540068f6111a0c976021bf33dfd0")
        self.assertEqual(self.packet["timings"], digest(ROOT / "timings.json"))
        self.assertEqual(scaling.benchmark_times([read(ROOT / f"pr56-{key}.json") for key in "abcdefgh"]),
                         self.packet["pr"])
        self.assertEqual(self.packet["pr"], read(ROOT / "incremental.json"))

    def test_previous_observations_and_locations(self):
        diff = read(ROOT / "prior56.json")
        self.assertEqual((diff["before"], diff["after"]), (swatch_study.ENGINE, study.ENGINE))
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
        self.assertEqual(self.packet["matchingHashes"]["hash56"], digest(ROOT / "checks.json"))

    def test_all_measurements(self):
        costs = study.timings()
        self.assertEqual(_json(costs), (ROOT / "timings.json").read_bytes())
        self.assertEqual(set(costs), set(study.HOSTS))
        for report in costs.values():
            self.assertEqual(report["engines"], dict(before=study.PRIOR, after=study.ENGINE))
            self.assertEqual(report["pairs"], dict(ns=12, peakBytes=4))
            items = report["groups"]
            self.assertEqual(set(items), {f"{m}/512/{n}" for m in ("paired", "ambiguous", "units")
                                          for n in (0, 1, 512)})
            self.assertEqual(items["paired/512/1"]["methods"], dict(mapped=511, scope=1))
            for group in items.values():
                for field, count in report["pairs"].items():
                    self.assertEqual(len(group[field]["pairedRatios"]), count)
                self.assertTrue(group["pages"])

    def test_answers_and_guards(self):
        cases = study.observations()
        self.assertEqual(cases, pending_study.observations())
        self.assertEqual((cases["cases"], cases["statsCases"]), (264, 264))
        self.assertEqual((cases["fullItems"], cases["pendingItems"]), (552, 420))
        self.assertEqual((cases["emptyCases"], cases["splitCases"], cases["boundedPages"]), (66, 198, 462))
        self.assertEqual(read(ROOT / "checks.json"), dict(engine=study.ENGINE, panels=cases))
