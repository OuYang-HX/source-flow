"""Check the three independent runs and the PR comparison against published data."""
from hashlib import sha256
import unittest

from evaluation.quality import (assertion_study, branch_study, graph_study, nest_study, palette_study,
                                isolation_study, brush_study as study,
                                scaling, stable_study, transfer_study, visit_study)
from evaluation.quality.replay import _json
from evaluation.quality.scaling import read, digest

ROOT = study.ROOT
RECEIPT = "2b0902d24b8e7040c94aac463dac3d36d65ca7d83116c159fa3d432b269ef07c"


class BrushReleaseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.packet = read(ROOT / "verification50.json")

    def test_inventory(self):
        self.assertEqual(digest(ROOT / "verification50.json"), RECEIPT)
        for name, key in self.packet["experiments"].items():
            self.assertEqual(digest(scaling.HERE.parents[1] / name), key, name)
        self.assertEqual(self.packet["engineTree"], "c9700c0af5243f4b1c6e5c3cd92b68fa95a498e1")
        self.assertEqual(self.packet["locks"], dict(A="fd723f2647425d12f579188de1914fc029b5fafa",
                                                   B="37348ae229c6f03b888984e03c04584f7b81461a"))
        stage = self.packet["stage"]
        self.assertEqual([row["os"] for row in stage["platforms"]], ["Linux", "Linux", "Windows"])
        self.assertEqual((stage["testsRun"], stage["success"], stage["skipped"]), (3274, True, 0))
        self.assertEqual(stage["currentEngineSha256"], study.ENGINE)
        self.assertEqual(stage["tree"], "b9998551f475bcb6dc3c2e58953da912dae1075b")
        self.assertEqual(self.packet["checks"], {k: read(ROOT / k / "checks.json") for k in study.HISTORY})
        self.assertEqual(self.packet["candidates"], {k: list(v) for k, v in study.HISTORY.items()})
        self.assertEqual(study.incremental(), self.packet["pr"])
        self.assertEqual(self.packet["pr"], read(ROOT / "incremental.json"))

    def test_previous_observations_and_locations(self):
        diff = read(ROOT / "prior50.json")
        self.assertEqual((diff["before"], diff["after"]), (isolation_study.ENGINE, study.ENGINE))
        self.assertEqual(sum(map(len, diff["evidence"].values())), 323)
        self.assertFalse(any(v["changes"] for v in diff["calls"].values()))
        self.assertFalse(any(v["changed"] for v in diff["sites"].values()))
        old = read(visit_study.ROOT / "verification46.json")["visits"]
        self.assertEqual(self.packet["matchingHashes"]["hash-visits"],
                         sha256(_json(dict(old, engine=study.ENGINE))).hexdigest())
        current = dict(samples=isolation_study.PANEL, engine=study.ENGINE,
                       comparison=read(isolation_study.ROOT / "checks.json")["comparison"])
        self.assertEqual(self.packet["matchingHashes"]["hash49"], sha256(_json(current)).hexdigest())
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

    def test_positions_and_typed_protections(self):
        data = study.observations()
        for marker, cohort, positions, regular, guards, positives, rows, solved in (
                ("A", "primary", 244, 160, 4, 64, 600, False),
                ("B", "primary", 244, 160, 4, 64, 600, True),
                ("B", "ink", 246, 192, 6, 106, 720, True)):
            record = data[marker][cohort]
            summary = record["overall"]
            self.assertEqual(record["sites"]["positions"], positions)
            self.assertEqual((record["sites"]["lost"], record["sites"]["changed"]), ([], []))
            self.assertEqual((summary["regular"], summary["located"], summary["positive"]),
                             (regular, regular, positives))
            self.assertEqual((summary["protection"], summary["protection_located"]), (guards, guards))
            self.assertEqual(record["regressions"], {})
            for name in ("before", "after"):
                arm = summary["arms"][name]
                correct = solved and name == "after"
                def expected(n):
                    return dict(exact=n if correct else 0, unresolved=0 if correct else n, unlocated=0, wrong=0)
                self.assertEqual(arm["cases"], expected(regular))
                self.assertEqual(arm["rows"], dict(enabled=expected(rows), disabled=expected(rows)))
                self.assertEqual((arm["protection_pass"], arm["protection_fail"]), (guards, 0))
                excluded = regular - positives if correct else 0
                self.assertEqual(summary["queues"][name], dict(TP=positives, FP=regular - positives - excluded,
                                                               TN=excluded, FN=0, sent=regular - excluded))

    def test_public_full_denominator(self):
        for result in study.observations().values():
            group = result["public"]
            self.assertEqual(group["sites"]["positions"], 98)
            self.assertEqual(group["sites"]["transitions"],
                             {"retain/retain": 14, "exclude/exclude": 14, "unknown/unknown": 70})
            self.assertFalse(any(group["regressions"].values()))
            for arm in ("before", "after"):
                finite = group[arm]["finite_assertions"]
                self.assertEqual(finite["methodsWithUnknown"], 66)
                total = finite["direct"]["overall"]
                self.assertEqual((total["methods"], total["positives"], total["negatives"]), (94, 34, 60))
                self.assertEqual([total["combined"][k] for k in ("tp", "fp", "tn", "fn")], [34, 46, 14, 0])

    def test_trials_and_workloads(self):
        results = study.timings()
        for name, hosts in results.items():
            self.assertEqual(tuple(hosts), study.HOSTS)
            for groups in hosts.values():
                jobs = dict(primary=164, public=98)
                if name == "B":
                    jobs.update(ink=198)
                self.assertEqual({k: v["jobs"] for k, v in groups.items()}, jobs)
                for measured in groups.values():
                    self.assertEqual(measured["pairs"], 24)
                    self.assertEqual("integers" in measured["contracts"]["after"], name == "B")
