"""Recompute the 0.37 comparisons without running any fixture."""
import unittest

from evaluation.quality import catalog, decision_costs, decisions_study as study, scaling
from evaluation.quality.replay import _json

ROOT = study.ROOT
RECEIPT = "bfb639ffc27c2e004d317bd6bd69490a3bb299b02ec3db4edfd4d65524401c93"


def read(name):
    return scaling.read(ROOT / (name + ".json"))


class DecisionRelease(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.receipt = read("verification37")
        cls.cells, cls.result = study.evidence()

    def test_release_receipt(self):
        self.assertEqual(scaling.digest(ROOT / "verification37.json"), RECEIPT)
        stage = self.receipt["stage"]
        self.assertEqual(stage["currentEngineSha256"], study.ENGINE)
        self.assertEqual((stage["success"], stage["testsRun"], stage["skipped"]), (True, 2786, 0))
        self.assertEqual([p["os"] for p in stage["platforms"]], ["Linux", "Linux", "Windows"])
        self.assertEqual(len(self.receipt["experiments"]), 49)
        for name, checksum in self.receipt["experiments"].items():
            self.assertEqual(scaling.digest(scaling.HERE.parents[1] / name), checksum, name)

    def test_historical_comparison(self):
        self.assertEqual(scaling.digest(ROOT / "prior37.json"),
                         self.receipt["matchingHashes"]["prior37-typedengine"])
        diff = read("prior37")
        self.assertEqual((diff["before"], diff["after"]), (study.totals.ENGINE, study.ENGINE))
        self.assertEqual(diff["files"], 323)
        self.assertEqual(sum(map(len, diff["evidence"].values())), 323)
        self.assertFalse(any(r["changes"] for r in diff["calls"].values()))
        self.assertFalse(any(r["changed"] for r in diff["sites"].values()))

    def test_transfer_preserves_prior_sql_answers(self):
        from evaluation.quality import storage_values_exercises as source
        self.assertEqual(scaling.digest(ROOT / "sql-transfer.json"),
                         self.receipt["matchingHashes"]["sql-transfer-typedengine"])
        record = read("sql-transfer")
        earlier = scaling.read(source.ROOT / "replay.json")
        self.assertEqual(earlier.pop("engine"), record["original"])
        earlier.pop("elapsedNs")
        self.assertNotEqual(record["original"], record["current"])
        self.assertEqual(len(earlier["rows"]), record["rows"])
        self.assertEqual(len(earlier["matrix"]), record["matrix"])
        self.assertEqual(study._sha(_json(earlier)), record["responseHash"])
        self.assertEqual(study._sha(_json(read("sql-table"))), record["inputHash"])
        self.assertTrue(record["stable"] and record["matrixStable"])

    def test_replay(self):
        self.assertEqual(self.result, read("observations"))
        self.assertEqual(read("summary"), dict(schema=1, engineSha256=study.ENGINE,
                         panels=self.result, evidence={"observations.json": scaling.digest(ROOT / "observations.json")}))
        self.assertEqual(self.result["reasons"]["reasons"], dict(solved=369, exhausted=2, invalid_source=18,
                         unsupported=53, invalid_input=11))
        mixed = self.result["mixed"]
        self.assertFalse(mixed["passed"])
        self.assertEqual((mixed["conformance"]["matched"], mixed["conformance"]["total"]), (132, 152))
        self.assertEqual(len(mixed["differences"]), 20)
        self.assertEqual(len({item["case"] for item in mixed["differences"]}), 5)
        self.assertEqual(mixed["full_row_agreement"]["matched"], 114)
        self.assertEqual(self.result["depth"], dict(total=56, passed=56, differences=[],
                         expected=dict(solved=32, exhausted=16, unsupported=8)))

    def test_two_call_panels(self):
        confirmation = self.result["confirmation"]
        for arm, value in (("prior", 16), ("current", 65)):
            self.assertEqual(confirmation[arm], dict(correct=value, total=96, guards=12, guard_failures=0, unsafe=0))
        self.assertFalse(any(v["lost"] for v in confirmation["groups"].values()))
        counts = self.result["counts"]
        self.assertEqual(sum(row["after"] for row in counts["byLanguage"].values()), 188)
        self.assertEqual(sum(row["before"] for row in counts["byLanguage"].values()), 148)
        self.assertEqual(sum(counts["guards"].values()), 20)
        self.assertEqual(len(counts["changes"]), 44)
        self.assertEqual(counts["unconditionalQueue"], 208)
        self.assertEqual(len(counts["retained"]), 16)

    def test_catalog(self):
        old = catalog._published(study.totals.ROOT)
        now = catalog._published(ROOT)
        self.assertEqual({k: now[k] for k in old}, old)
        self.assertEqual(len(now) - len(old), len(self.cells))
        self.assertEqual({(c["cwe"], c["language"]) for c in self.cells},
                         {(n, lang) for n in (1060, 1073) for lang in ("c", "python")})
        for c in self.cells:
            self.assertEqual(now[c["cwe"], c["language"]], c)
            self.assertEqual((c["positiveMissed"], c["negativeRetained"]), (0, c["negative"]))
        rows, _ = catalog.assemble(ROOT)
        self.assertEqual(catalog.export(rows), (ROOT / "overview.csv").read_bytes())
        self.assertEqual(read("census")["anyExercise"], 190)
        self.assertEqual(catalog.summarize(rows)["cells"],
                         dict(fact=621, pair=666, open=8971, juliet=6, outside=263))

    def test_raw_timings(self):
        self.assertEqual(scaling.benchmark_times([read("pr37-" + s) for s in "abcdefgh"]), self.receipt["pr"])
        self.assertEqual(read("benchmarks"), decision_costs.summarize(ROOT.parent / "decision_costs"))
