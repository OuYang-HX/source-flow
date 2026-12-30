"""Validate the publication against all three independent captures."""
from hashlib import sha256
import unittest

from evaluation.quality import (assertion_study, branch_study, graph_study, nest_study, palette_study,
                                isolation_study, brush_study, pending_study, tiles_study, chalk_study, picks_study, swatch_study, pair_study, badge_study, reuse_study, axis_study, gouache_study, pigment_study, number_study, wire_study as study,
                                scaling, stable_study, transfer_study, visit_study)
from evaluation.quality.replay import _json
from evaluation.quality.scaling import read, digest

ROOT = study.ROOT
RECEIPT = "578fb3f29cc0f99296c594b0e50fc03702cef129181f740c6839d12536f13855"


class WireReleaseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.packet = read(ROOT / "verification63.json")

    def test_inventory(self):
        self.assertEqual(digest(ROOT / "verification63.json"), RECEIPT)
        for name, key in self.packet["experiments"].items():
            self.assertEqual(digest(scaling.HERE.parents[1] / name), key, name)
        self.assertEqual(self.packet["engineTree"], "65e0b947918d6c80011ff01fa956b04b89a77072")
        self.assertEqual(self.packet["pilot"], "24c3ae39fa29f7d445d46f73ff8f8072bdda03a8")
        stage = self.packet["stage"]
        self.assertEqual([row["os"] for row in stage["platforms"]], ["Linux", "Linux", "Windows"])
        self.assertEqual((stage["testsRun"], stage["success"], stage["skipped"]), (3560, True, 0))
        self.assertEqual(stage["currentEngineSha256"], study.ENGINE)
        self.assertEqual(stage["tree"], "24c3ae39fa29f7d445d46f73ff8f8072bdda03a8")
        self.assertEqual(self.packet["previousTree"], "81d014092fef36977a908deb74f929c4cc8abba0")
        self.assertEqual(self.packet["timings"], digest(ROOT / "timings.json"))
        self.assertEqual(scaling.benchmark_times([read(ROOT / f"pr63-{key}.json") for key in "abcdefgh"]),
                         self.packet["pr"])
        self.assertEqual(self.packet["pr"], read(ROOT / "incremental.json"))

    def test_previous_observations_and_locations(self):
        diff = read(ROOT / "prior63.json")
        self.assertEqual((diff["before"], diff["after"]), (number_study.ENGINE, study.ENGINE))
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
        self.assertEqual(self.packet["matchingHashes"]["hash63"], digest(ROOT / "checks.json"))

    def test_all_measurements(self):
        controls = study.observations()
        self.assertEqual(controls["rows"], 38)
        self.assertEqual(controls["reasons"], {"solved": 34, "invalid_input": 3, "unsupported": 1})
        captures = study.timings()
        self.assertEqual(set(captures), set(study.HOSTS))
        for report in captures.values():
            self.assertEqual(report["reasons"], controls["reasons"])
            self.assertEqual(report["samples"], {"ns": 12, "peakBytes": 4})
            groups = {(x["rows"], x["window"]) for x in report["results"]}
            self.assertEqual(groups, {(r, w) for r in (38, 1216) for w in (1, 32, 256)})
            self.assertEqual(report["controls"][0]["answers"],
                             "e9563a717a2767bdf7285366f6966b6fb8091219bfbcec15315a09ffc0ae9d48")
