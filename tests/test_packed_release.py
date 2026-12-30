"""Recompute the 0.38 comparisons without running any fixture."""
import unittest
from copy import deepcopy
from hashlib import sha256

from evaluation.quality import batch_study as study, decisions_study as previous, scaling
from evaluation.quality.replay import _json

ROOT = study.ROOT
RECEIPT = "5bb9ba6045feea00e881f05a72088aa4497b315a065cfef6360a1490ccedaf6c"


def read(name):
    return scaling.read(ROOT / (name + ".json"))


class PackedRelease(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.receipt = read("verification38")
        cls.result = study.summarize()

    def test_release_receipt(self):
        self.assertEqual(scaling.digest(ROOT / "verification38.json"), RECEIPT)
        stage = self.receipt["stage"]
        self.assertEqual(stage["currentEngineSha256"], study.ENGINE)
        self.assertEqual((stage["success"], stage["testsRun"], stage["skipped"]), (True, 2816, 0))
        self.assertEqual([p["os"] for p in stage["platforms"]], ["Linux", "Linux", "Windows"])
        self.assertEqual(len(self.receipt["experiments"]), 31)
        for name, checksum in self.receipt["experiments"].items():
            self.assertEqual(scaling.digest(scaling.HERE.parents[1] / name), checksum, name)

    def test_historical_comparison(self):
        self.assertEqual(scaling.digest(ROOT / "prior38.json"),
                         self.receipt["matchingHashes"]["prior38-packedengine"])
        diff = read("prior38")
        self.assertEqual((diff["before"], diff["after"]), (previous.ENGINE, study.ENGINE))
        self.assertEqual(diff["files"], 323)
        self.assertEqual(sum(map(len, diff["evidence"].values())), 323)
        self.assertFalse(any(r["changes"] for r in diff["calls"].values()))
        self.assertFalse(any(r["changed"] for r in diff["sites"].values()))

        for filename, checksum in self.receipt["protected"].items():
            if filename == "summary.json":
                before = scaling.read(previous.ROOT / filename)
                before["engineSha256"] = study.ENGINE
                self.assertEqual(sha256(_json(before)).hexdigest(), checksum)
            else:
                self.assertEqual(scaling.digest(previous.ROOT / filename), checksum, filename)

    def test_raw_samples(self):
        self.assertEqual(self.result, read("timings"))
        self.assertEqual(self.result["parity"]["positions"], 152)
        self.assertEqual(self.result["parity"]["reasons"], dict(solved=60, indeterminate=82, invalid_input=10))
        self.assertEqual(self.result["parity"]["differences"], 0)
        for host in self.result["hosts"].values():
            self.assertEqual(host["paired"]["statuses"], dict(solved=105, indeterminate=27))
            self.assertEqual(len(host["paired"]["groups"]), 8)
            for key in "AB":
                self.assertEqual(len(host["legacy"][key]), 17)
                self.assertEqual(host["legacy"][key]["value/2048/2048"]["unresolved"], 1024)

    def test_bad_totals_are_rejected(self):
        sample = read("linux-a/paired")
        for key, item in [("total_ns", "A"), ("cases", "concat"), ("statuses", "local")]:
            bad = deepcopy(sample)
            if key == "total_ns":
                bad[key][item][0] += 1
            elif key == "cases":
                bad[key][item]["B"][0] = 0
            else:
                bad[key][item].clear()
            with self.assertRaises(ValueError):
                study.paired(bad)

    def test_primary_and_repeat_both_reported(self):
        self.assertEqual(scaling.benchmark_times([read("pr38-" + s) for s in "abcdefgh"]), self.receipt["pr"])
        control = ROOT.parent / "packed_control"
        self.assertEqual(scaling.digest(control / "repeat.json"),
                         "3ecf3abc22959dba39944c3fb2ab5a2284b5d8746f284d311723e78c40b00487")
        repeat = scaling.read(control / "repeat.json")
        for name, checksum in repeat["hashes"].items():
            self.assertEqual(scaling.digest(control / name), checksum)
        self.assertEqual(scaling.benchmark_times([scaling.read(control / ("pr38idle-" + s + ".json"))
                                                  for s in "abcdefgh"]), repeat["results"])
