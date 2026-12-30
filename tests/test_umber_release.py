"""Validate the publication against all three independent captures."""
from hashlib import sha256
import unittest

from evaluation.quality import (assertion_study, branch_study, graph_study, nest_study, palette_study,
                                isolation_study, brush_study, pending_study, tiles_study, chalk_study, picks_study, swatch_study, pair_study, badge_study, reuse_study, axis_study, gouache_study, pigment_study, number_study, wire_study, tint_study, ruler_study, pastel_study, glaze_study, hue_study, ochre_study, umber_study as study,
                                scaling, stable_study, transfer_study, visit_study)
from evaluation.quality.replay import _json
from evaluation.quality.scaling import read, digest

ROOT = study.ROOT
RECEIPT = "5f86ca34c8d8940aa4756bc10147ab83d768ce93dc94526caddb9e069b1ea415"


class UmberReleaseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.packet = read(ROOT / "verification70.json")

    def test_inventory(self):
        self.assertEqual(digest(ROOT / "verification70.json"), RECEIPT)
        for name, key in self.packet["experiments"].items():
            self.assertEqual(digest(scaling.HERE.parents[1] / name), key, name)
        self.assertEqual(self.packet["engineTree"], "4e2a0043f292a711e889e608fa0ea316fd85601d")
        self.assertEqual(self.packet["pilot"], "8cd66188dc47ef7e155ae2a971b5a7d41d2dccd5")
        stage = self.packet["stage"]
        self.assertEqual([row["os"] for row in stage["platforms"]], ["Linux", "Linux", "Windows"])
        self.assertEqual((stage["testsRun"], stage["success"], stage["skipped"]), (3704, True, 0))
        self.assertEqual(stage["currentEngineSha256"], study.ENGINE)
        self.assertEqual(stage["tree"], "7d40abb922366a7c73e223433daf74f793a60d37")
        self.assertEqual(self.packet["previousTree"], "73411c0b1d1e28d3cc41ad8f4314141acfbc3cca")
        self.assertEqual(self.packet["timings"], digest(ROOT / "timings.json"))
        self.assertEqual(scaling.benchmark_times([read(ROOT / f"pr70-{key}.json") for key in "abcdefgh"]),
                         self.packet["pr"])
        self.assertEqual(self.packet["pr"], read(ROOT / "incremental.json"))

    def test_previous_observations_and_locations(self):
        diff = read(ROOT / "prior70.json")
        self.assertEqual((diff["before"], diff["after"]), (ochre_study.ENGINE, study.ENGINE))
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
        checks = dict(read(hue_study.ROOT / "checks.json"), engine=study.ENGINE)
        self.assertEqual(self.packet["matchingHashes"]["hash68"], sha256(_json(checks)).hexdigest())
        checks = dict(read(ochre_study.ROOT / "checks.json"), engine=study.ENGINE)
        self.assertEqual(self.packet["matchingHashes"]["hash69"], sha256(_json(checks)).hexdigest())
        self.assertEqual(self.packet["matchingHashes"]["hash70"], digest(ROOT / "checks.json"))

    def test_all_measurements(self):
        timings = study.timings()
        self.assertEqual(_json(timings), (ROOT / "timings.json").read_bytes())
        for report in timings.values():
            self.assertEqual((report["jobs"], report["pairs"]), (218, 24))
            for key in ("cold", "repeat"):
                self.assertEqual(len(report["groups"]["all"][key]["afterOverBefore"]), 24)

    def test_selector_and_control(self):
        old, new = (read(ROOT / (name + ".json")) for name in ("controls", "checks"))
        self.assertEqual((old["engine"], new["engine"]), (study.PRIOR, study.ENGINE))
        self.assertEqual(old["rule"], new["rule"])
        probe = study.study
        self.assertEqual(new["rule"], sha256(probe.finite_positions.render(probe.RULES) + (probe.HERE / "assertions" / "java.yml").read_bytes()).hexdigest())
        self.assertEqual((old["raw"], old["legacy"], new["legacy"]), (study.LEGACY,) * 3)
        self.assertEqual((new["observations"], new["raw"]), (study.SCORES, study.RAW))

    def test_answers_and_guards(self):
        report = study.observations()
        self.assertEqual((report["positions"], report["targets"]), (458, 218))
        panels = dict(all=96, expression=32, assertion=32, guard=32, calibration=48, holdout=48)
        self.assertEqual(set(report["primary"]), set(panels))
        for tag, n in panels.items():
            row = report["primary"][tag]
            before = dict(exact=0, wrong=0, missed=0, unknown=n, refused=n//4, guardFailures=0)
            self.assertEqual(row["before"], before)
            self.assertEqual(row["after"], dict(before, exact=n, unknown=0))

    def test_previously_seen_positions_and_method_denominators(self):
        panel = study.observations()["public"]
        self.assertEqual((panel["positions"], panel["conflicts"], panel["regressions"]), (98, [], []))
        self.assertEqual(panel["transitions"], {"retain/retain": 18, "exclude/exclude": 18,
                         "unknown/exclude": 46, "unknown/unknown": 16})
        self.assertEqual(panel["verdicts"], {"retain/always-false": 18, "exclude/always-true": 18,
                         "unknown/always-false": 16, "unknown/always-true": 46})
        results = panel["scores"]
        self.assertEqual(results["original"], results["before"])
        for arm, unknown, fp in (("before", 62, 42), ("after", 16, 0)):
            r = results[arm]
            self.assertEqual((len(r["records"]), r["methodsWithUnknown"]), (94, 58 if fp else 16))
            self.assertEqual(r["sites"], dict(exclude=80-unknown, retain=18, unknown=unknown))
            for path in ("direct", "fallback"):
                m = r[path]["byCwe"]["617"]["combined"]
                self.assertEqual((m["tp"], m["fp"], m["fn"], m["tn"], m["reviews"]),
                                 (34, fp, 0, 60-fp, 34+fp))
            for split, positives, negatives, old in (("calibration", 10, 18, 12), ("held", 24, 42, 30)):
                item = r["split"][split]["byCwe"]["617"]["combined"]
                self.assertEqual((item["tp"], item["fp"], item["fn"], item["tn"]),
                                 (positives, old if fp else 0, 0, negatives-(old if fp else 0)))
