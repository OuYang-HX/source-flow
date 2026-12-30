"""Audit the frozen 0.36 records without scanning or executing the fixtures."""
import unittest

from evaluation.quality import call_costs, call_locator_cost, catalog, edit_scale, scaling, totals_study as study, updates

ROOT = study.ROOT
RECEIPT = "a8edc83566ea2e5199b465c27b6b3385146137a9208427d8c40cae9fa3bd7589"


def read(name):
    return scaling.read(ROOT / (name + ".json"))


class TotalsRelease(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.receipt = read("verification36")

    def test_release_receipt(self):
        self.assertEqual(scaling.digest(ROOT / "verification36.json"), RECEIPT)
        stage = self.receipt["stage"]
        self.assertEqual(stage["currentEngineSha256"], study.ENGINE)
        self.assertEqual((stage["success"], stage["testsRun"], stage["skipped"]), (True, 2748, 0))
        self.assertEqual([p["os"] for p in stage["platforms"]], ["Linux", "Linux", "Windows"])
        self.assertEqual(len(self.receipt["experiments"]), 42)
        for name, checksum in self.receipt["experiments"].items():
            self.assertEqual(scaling.digest(scaling.HERE.parents[1] / name), checksum, name)

    def test_historical_comparison(self):
        self.assertEqual(scaling.digest(ROOT / "direct36.json"),
                         self.receipt["matchingHashes"]["direct36-totalengine"])
        diff = read("direct36")
        self.assertEqual((diff["before"], diff["after"]), (updates.ENGINE, study.ENGINE))
        self.assertEqual(diff["files"], 323)
        self.assertEqual(sum(map(len, diff["evidence"].values())), 323)
        self.assertFalse(any(r["changes"] for r in diff["calls"].values()))
        self.assertFalse(any(r["changed"] for r in diff["sites"].values()))

    def test_replay(self):
        cells, result = study.evidence()
        self.assertEqual(result, read("observations"))
        self.assertEqual(read("summary"), dict(schema=1, engineSha256=study.ENGINE,
                         panels=result, evidence={"observations.json": scaling.digest(ROOT / "observations.json")}))
        self.assertEqual(len(cells), 16)
        self.assertEqual(result["files"], 208)
        self.assertEqual(result["sites"], 1570)
        self.assertEqual(result["scores"], {side: {"pass": 84, "completeness": 20}
                                            for side in ("client", "server")})
        self.assertEqual(result["ranges"]["all/joint"], dict(exact=148, unknown=40, declined=20))
        self.assertEqual(result["ranges"]["java/sum"], dict(exact=10, wider=12, declined=2))
        self.assertEqual(result["thresholds"]["all/occurrences"], dict(tp=122, tn=22, fp=40, fn=4, control=20))
        self.assertTrue(all(c["positiveMissed"] == 0 and c["negativeRetained"] == c["negative"]
                            and c["negative"] and c["positive"] for c in cells))
        old = catalog._published(study.joins.ROOT)
        now = catalog._published(ROOT)
        self.assertEqual({k: now[k] for k in old}, old)
        self.assertEqual(len(now) - len(old), len(cells))
        for c in cells:
            self.assertEqual(now[c["cwe"], c["language"]], c)
        rows, _ = catalog.assemble(ROOT)
        self.assertEqual(catalog.export(rows), (ROOT / "overview.csv").read_bytes())
        self.assertEqual(read("census")["anyExercise"], 190)
        self.assertEqual(catalog.summarize(rows)["codes"], dict(fact=105, syntax=79, open=767, scored=6))

    def test_bounds_and_thresholds_are_separate(self):
        truth = dict(complete=True, minCount="2", maxCount="6")
        self.assertEqual(study._grade(truth, (1, 7), 3), "wider")
        self.assertEqual(study._grade(truth, (1, 5), 3), "excludes")
        self.assertEqual(study._binary(truth, (1, 5), 3), "tp")
        self.assertEqual(study._binary(truth, (2, 3), 3), "fn")
        self.assertEqual(study._binary(truth, None, 6), "unknown-negative")

    def test_raw_timings(self):
        self.assertEqual(scaling.benchmark_times([read("pr36-" + s) for s in "abcdefgh"]), self.receipt["pr"])
        self.assertEqual(read("benchmarks")["locators"], call_locator_cost.summarize(ROOT / "locator.jsonl"))
        self.assertEqual(read("benchmarks")["queries"], call_costs.summarize(ROOT.parent / "call_costs"))
        folder = ROOT.parent / "edit_scale"
        rows = (folder / "pairs.jsonl").read_bytes().splitlines()
        self.assertEqual(edit_scale.summarize(rows), scaling.read(folder / "summary.json"))
        for r in edit_scale.summarize(rows):
            self.assertEqual(r["incrementalFiles"], [r["changed"] if r["width"] == "local" else 0])
