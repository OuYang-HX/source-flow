"""Recompute the 0.39 contract, complete structural positions and fixed budgets."""
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import unittest

from evaluation.quality import batch_study as packed, catalog, decisions_study as old, scaling, transfer_study as study
from evaluation.quality.replay import _json

ROOT = study.ROOT
RECEIPT = "daf78e14b11bd373f0e8e24134d9cb78d192b1ccb929917abb0581da743e136a"


def read(name):
    return scaling.read(ROOT / (name + ".json"))


class TransferRelease(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.receipt = read("verification39")
        cls.cells, cls.result = study.evidence()

    def test_registration_and_provenance(self):
        self.assertEqual(scaling.digest(ROOT / "verification39.json"), RECEIPT)
        stage = self.receipt["stage"]
        self.assertEqual(stage["currentEngineSha256"], study.ENGINE)
        self.assertEqual((stage["success"], stage["testsRun"], stage["skipped"]), (True, 2848, 0))
        self.assertEqual([p["os"] for p in stage["platforms"]], ["Linux", "Linux", "Windows"])
        self.assertEqual(self.receipt["engineTree"], "5372c67a114646b2df5ab6b4581a1c23c90f0a85")
        for name, sha in self.receipt["experiments"].items():
            self.assertEqual(scaling.digest(scaling.HERE.parents[1] / name), sha, name)
        original = study.panel.REGISTER.parents[2] / "transfer_cases.py"
        restored = original.read_bytes().replace(b'Path(__file__).resolve().parent /',
                                                b'Path(__file__).resolve().parents[2] /')
        self.assertEqual(sha256(restored).hexdigest(),
                         "5dbc9ed5ee4be25adfe856990cc6af51eb5031c0f7029e7a3fe8685bce04339a")

    def test_earlier_evidence(self):
        self.assertEqual(scaling.digest(ROOT / "prior39.json"),
                         self.receipt["matchingHashes"]["prior39-transferengine"])
        diff = read("prior39")
        self.assertEqual((diff["before"], diff["after"]), (packed.ENGINE, study.ENGINE))
        self.assertEqual(sum(map(len, diff["evidence"].values())), 323)
        self.assertEqual(diff["files"], 323)
        self.assertFalse(any(v["changes"] for v in diff["calls"].values()))
        self.assertFalse(any(v["changed"] for v in diff["sites"].values()))
        for name, sha in self.receipt["protected"].items():
            if name == "summary.json":
                original = scaling.read(old.ROOT / name)
                original["engineSha256"] = study.ENGINE
                self.assertEqual(sha256(_json(original)).hexdigest(), sha)
            else:
                self.assertEqual(scaling.digest(old.ROOT / name), sha)

    def test_original_and_reversed_queries(self):
        self.assertEqual(self.result, read("observations"))
        self.assertEqual(self.result["syntax"], dict(positions=610, selected=320, unassigned=290))
        self.assertEqual(self.result["before"], dict(questions=120, complete=20, fullSet=110,
                         reported=160, matched=150, expected=170, completeAndFullSet=10))
        self.assertEqual(self.result["after"], {"questions": 120, "routes": 170, "all-copies": 50,
                                              "no-copy": 50, "mixed": 20})
        self.assertEqual(self.result["guards"], dict(unsupported=30, solved=10))
        self.assertEqual(len(self.result["previousDifferences"]), 10)
        self.assertEqual(self.result["unconditionalQueue"], 120)
        for item in self.result["byLanguage"].values():
            self.assertEqual((item["score/correct"], item["guard/correct"], item["guard/unresolved"]),
                             (12, 1, 3))

    def test_invalid_evidence_does_not_pass(self):
        r = study.panel.frozen()[1][0]
        with self.assertRaises(ValueError):
            study._check_anchors(r, [r["receiver"]["byteOffset"]])
        bindings = read("raw")["rows"]
        record = deepcopy(bindings[r["id"]])
        bad = record["raw"]["answer"]["facts"]["input_transfer"]
        bad["routes"][0]["calls"].clear()
        with self.assertRaises(ValueError):
            study._row(r, record)
        self.assertEqual(study.panel.classify(r, record), "location_error")
        unknown = next(v for v in bindings.values() if v["raw"]["reason"] == "unsupported")
        unknown["raw"]["answer"]["facts"]["input_transfer"]["routes"] = [{}]
        with self.assertRaises(ValueError):
            study._row(r, unknown)

    def test_prior_cells_remain_identical(self):
        prior = catalog._published(old.ROOT)
        rows, now = catalog.assemble(ROOT)
        self.assertEqual({k: now[k] for k in prior}, prior)
        self.assertEqual(len(now) - len(prior), len(self.cells))
        self.assertEqual(len(self.cells), 10)
        for cell in self.cells:
            self.assertEqual(now[1475, cell["language"]], cell)
            self.assertEqual((cell["positive"], cell["negative"], cell["positiveMissed"],
                              cell["negativeRetained"], cell["unknown"]), (7, 5, 0, 5, 0))
        self.assertEqual(catalog.export(rows), (ROOT / "overview.csv").read_bytes())
        self.assertEqual(catalog.summarize(rows)["cells"],
                         dict(fact=631, pair=666, open=8961, juliet=6, outside=263))
        self.assertEqual(read("census")["codes"], dict(fact=106, syntax=79, open=766, scored=6))

    def test_recompute_all_time_samples(self):
        reports = study.timings()
        self.assertEqual(reports, read("timings"))
        for report in reports.values():
            labels = Counter()
            self.assertEqual(len(report["groups"]), 24)
            for group in report["groups"]:
                keys = [k for k in group["counts"] if k.startswith("measured/first/")]
                self.assertEqual(len(keys), 1)
                self.assertEqual(group["counts"][keys[0]], 16)
                labels[keys[0]] += 1
            self.assertEqual(labels, {"measured/first/solved": 12, "measured/first/exhausted": 12})
        self.assertEqual(scaling.benchmark_times([read("pr39-" + s) for s in "abcdefgh"]), self.receipt["pr"])
