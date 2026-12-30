"""Reproduce engine, data, oracle and measurement checks for the release fixtures."""
from hashlib import sha256
import unittest

from evaluation.quality import scaling as scale
from evaluation.quality.replay import _json

ROOT = scale.ROOT
RECEIPT = "1d987209a62c7cf8e0adb37ed58a0cbd73f4722782bf42f30853a918a5954416"


def read(name):
    return scale.read(ROOT/(name+".json"))


class ScalingRelease(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.receipt = read("verification32")
        cls.stage = cls.receipt["stage"]
        cls.engine = cls.stage["currentEngineSha256"]

    def test_sources_and_archives(self):
        self.assertEqual(scale.digest(ROOT/"verification32.json"), RECEIPT)
        self.assertEqual(self.receipt["releaseCandidate"], scale.CANDIDATE)
        self.assertEqual((self.stage["success"],self.stage["testsRun"],self.stage["skipped"]),
                         (True, 2565, 0))
        self.assertEqual([v["os"].lower() for v in self.stage["platforms"]], ["linux","linux","windows"])
        for key,folder in (("experiments",scale.HERE),("files",ROOT)):
            for name,digest in self.receipt[key].items():
                self.assertEqual(scale.digest(folder/name), digest, name)

    def test_no_grade_or_site_changes(self):
        old = scale.read(scale.batches.FROZEN/"verification31.json")
        diff = read("equivalent32")
        hashes = self.receipt["matchingHashes"]
        self.assertEqual(scale.digest(ROOT/"equivalent32.json"), hashes["changes32-scalingengine"])
        self.assertEqual((diff["before"],diff["after"]), (old["stage"]["currentEngineSha256"],self.engine))
        self.assertEqual(diff["files"], sum(map(len,diff["evidence"].values())))
        self.assertEqual(diff["files"], 320)
        self.assertFalse(any(r["changes"] for r in diff["calls"].values()))
        self.assertFalse(any(r["changed"] for r in diff["sites"].values()))
        measured = dict(old["measured"], **{"summary.json":scale.digest(ROOT/"summary.json")})
        self.assertEqual(self.receipt["measured"], measured)
        self.assertEqual(sha256(_json(measured)).hexdigest(), hashes["hash31-scalingengine"])
        self.assertEqual(read("summary")["engineSha256"], self.engine)
        self.assertEqual(read("summary")["evidence"], diff["evidence"]["batches"])

    def test_equal_work_distributions(self):
        for name in ("pr32","pr32single"):
            times = scale.benchmark_times([read(name+"-"+z) for z in "abcdefgh"])
            self.assertEqual(times, self.receipt["pr"][name])

    def test_independent_recounts(self):
        summary = dict(views=scale.views(), liveness=scale.liveness(), syntax=scale.syntax())
        self.assertEqual(sha256(_json(summary)).hexdigest(), self.receipt["offlineDigest"])
        self.assertTrue(summary["syntax"]["ok"])
        self.assertEqual(summary["syntax"]["samples"]["measured"], 480)
        self.assertEqual(summary["views"]["pr"]["measured"], 42*21)
        cells = summary["views"]["queries"]["dense5000"]
        self.assertEqual(cells["base"]["groups"]["all"]["correct"], 1024)
        results = cells["candidate"]["groups"]["all"]
        self.assertEqual([results[k] for k in ("state.right","state.open","interval.right","wrong")],
                         [7500,2500,10000,0])
        for key in ("paired","checked","final","second"):
            counts = summary["liveness"][key]["recount"]
            self.assertEqual(counts["comparisons"], 3*6744)
            self.assertEqual(counts["rustOverPython"]["public/all/all/wallNs"]["n"], 24)

    def test_omit_or_duplicate_observations(self):
        with self.assertRaises(ValueError):
            scale._stream_rows([])
        with self.assertRaises(ValueError):
            scale._stream_rows([dict(round=0,files=100,arm="A")]*36)
        with self.assertRaises(ValueError):
            scale.benchmark_times([])
