"""Validate the publication against all three independent captures."""
from hashlib import sha256
import unittest

from evaluation.quality import (assertion_study, branch_study, graph_study, nest_study, palette_study,
                                isolation_study, brush_study, pending_study, tiles_study, chalk_study, picks_study, swatch_study, pair_study, badge_study, reuse_study, axis_study, gouache_study, pigment_study, number_study, wire_study, tint_study, ruler_study as study,
                                scaling, stable_study, transfer_study, visit_study)
from evaluation.quality.replay import _json
from evaluation.quality.scaling import read, digest

ROOT = study.ROOT
RECEIPT = "f07394c75b0279c279fc22553b24cf42028ad66688d98c2b20531bab5c3aea62"


class RulerReleaseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.packet = read(ROOT / "verification65.json")

    def test_inventory(self):
        self.assertEqual(digest(ROOT / "verification65.json"), RECEIPT)
        for name, key in self.packet["experiments"].items():
            self.assertEqual(digest(scaling.HERE.parents[1] / name), key, name)
        self.assertEqual(self.packet["engineTree"], "b2a24a60c43a23e96f4a02b52ade7ec96448cd67")
        self.assertEqual(self.packet["pilot"], "5e9eb50d5add8d3fdc1f26d6818b66ace471edac")
        stage = self.packet["stage"]
        self.assertEqual([row["os"] for row in stage["platforms"]], ["Linux", "Linux", "Windows"])
        self.assertEqual((stage["testsRun"], stage["success"], stage["skipped"]), (3594, True, 0))
        self.assertEqual(stage["currentEngineSha256"], study.ENGINE)
        self.assertEqual(stage["tree"], "5a2f0b05eb71c0e6e45ec96702d3429228baa3b3")
        self.assertEqual(self.packet["previousTree"], "07216b12dd107c5e36838eaacbb3ab301330f8d9")
        self.assertEqual(self.packet["timings"], digest(ROOT / "timings.json"))
        self.assertEqual(scaling.benchmark_times([read(ROOT / f"pr65-{key}.json") for key in "abcdefgh"]),
                         self.packet["pr"])
        self.assertEqual(self.packet["pr"], read(ROOT / "incremental.json"))

    def test_previous_observations_and_locations(self):
        diff = read(ROOT / "prior65.json")
        self.assertEqual((diff["before"], diff["after"]), (tint_study.ENGINE, study.ENGINE))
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
        self.assertEqual(self.packet["matchingHashes"]["hash65"], digest(ROOT / "checks.json"))

    def test_all_measurements(self):
        timings = study.timings()
        self.assertEqual(_json(timings), (ROOT / "timings.json").read_bytes())
        for report in timings.values():
            self.assertEqual((report["jobs"], report["pairs"]), (116, 24))
            for key in ("cold", "repeat"):
                self.assertEqual(len(report["groups"]["all"][key]["afterOverBefore"]), 24)

    def test_selector_and_control(self):
        old, new = (read(ROOT / (name + ".json")) for name in ("controls", "checks"))
        self.assertEqual((old["engine"], new["engine"]), (study.PRIOR, study.ENGINE))
        self.assertEqual(old["rule"], new["rule"])
        probe = study.study
        self.assertEqual(new["rule"], sha256(probe.finite_positions.render(probe.RULES)).hexdigest())
        self.assertEqual((old["raw"], old["legacy"], new["legacy"]), (study.LEGACY,) * 3)
        self.assertEqual((new["observations"], new["raw"]), (study.SCORES, study.RAW))

    def test_answers_and_guards(self):
        report = study.observations()
        self.assertEqual((report["targets"], report["positions"], report["inputs"], report["reached"]),
                         (116, 508, 290816, 287010))
        regular, guards = (report["total"][k] for k in ("regular", "protection"))
        self.assertEqual(regular["before"]["metrics"], {"exact-set": 36, "wide": 60})
        self.assertEqual(regular["after"]["metrics"], {"exact-set": 72, "wide": 24})
        self.assertEqual(regular["transitions"], {"exact-set/exact-set": 36, "wide/exact-set": 36,
                                                  "wide/wide": 24})
        self.assertEqual(guards["after"]["metrics"], {"exact-set": 12, "exact-interval": 4, "wide": 4})
        for key, panel, size, a, b in (
                ("regular", regular, 96, 36, 72), ("protection", guards, 20, 16, 16),
                ("stable", report["history"]["stable"], 88, 42, 42),
                ("transfer", report["history"]["transfer"], 342, 255, 255)):
            with self.subTest(group=key):
                self.assertEqual((panel["size"], panel["before"]["strictSuccess"],
                                  panel["after"]["strictSuccess"]), (size, a, b))
                self.assertEqual((panel["strictSuccessGained"], panel["strictSuccessLost"],
                                  panel["soundSupportLost"], panel["extremaTightLost"]), (b-a, 0, 0, 0))
                for arm in ("before", "after"):
                    row = panel[arm]
                    self.assertEqual((row["invalid"], row["missed"], row["valuesExclude"],
                                      row["intervalExcludes"], row["evidenceProblems"]), (0, 0, 0, 0, {}))
                    if key in ("regular", "protection"):
                        self.assertEqual(row["soundSupport"], size)
                if key != "regular":
                    self.assertTrue(all(k.split("/")[0] == k.split("/")[1] for k in panel["transitions"]))
