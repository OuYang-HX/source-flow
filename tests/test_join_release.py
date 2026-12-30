"""Recount the frozen 0.33 exercises and measurements without live scanners."""
from hashlib import sha256
import unittest

from evaluation.cwe import inventory
from evaluation.quality import catalog, joins, scaling
from evaluation.quality.replay import _json

ROOT = joins.ROOT
RECEIPT = "1402f6fce97400e657a8d9f5abee12759074a73c6a0f7806922b95f618b1fdb6"


def read(name):
    return scaling.read(ROOT / (name + ".json"))


class JoinRelease(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.receipt = read("verification33")

    def test_release_receipt(self):
        self.assertEqual(scaling.digest(ROOT / "verification33.json"), RECEIPT)
        stage = self.receipt["stage"]
        self.assertEqual(stage["currentEngineSha256"], joins.ENGINE)
        self.assertEqual((stage["success"], stage["testsRun"], stage["skipped"]), (True, 2638, 0))
        self.assertEqual([p["os"] for p in stage["platforms"]], ["Linux", "Linux", "Windows"])
        self.assertEqual(len(self.receipt["experiments"]), 88)
        for name, checksum in self.receipt["experiments"].items():
            self.assertEqual(scaling.digest(scaling.HERE / name), checksum, name)
        measured = {name: scaling.digest(ROOT / name) for name in self.receipt["measured"]}
        self.assertEqual(measured, self.receipt["measured"])
        self.assertEqual(sha256(_json(measured)).hexdigest(),
                         self.receipt["matchingHashes"]["hash33-joinsbridge"])

    def test_historical_comparisons(self):
        previous = scaling.read(scaling.ROOT / "equivalent32.json")
        for name, key, before in (("equivalent33", "changes32-joinsengine", previous["before"]),
                                  ("direct33", "direct33-joinsengine", joins.BASE)):
            with self.subTest(report=name):
                diff = read(name)
                self.assertEqual(scaling.digest(ROOT / (name + ".json")), self.receipt["matchingHashes"][key])
                self.assertEqual((diff["before"], diff["after"]), (before, joins.ENGINE))
                self.assertEqual(diff["files"], 320)
                self.assertEqual(sum(map(len, diff["evidence"].values())), 320)
                self.assertFalse(any(r["changes"] for r in diff["calls"].values()))
                self.assertFalse(any(r["changed"] for r in diff["sites"].values()))

    def test_raw_timings(self):
        for machine in ("a", "b", "windows"):
            with self.subTest(machine=machine):
                results = joins.distribution(ROOT / machine)
                self.assertEqual(len(results), 12)
                self.assertEqual(results, self.receipt["cost"][machine])
        packets = [read("pr33-" + suffix) for suffix in "abcdefgh"]
        self.assertEqual(scaling.benchmark_times(packets), self.receipt["pr"])

    def test_offline_scores_and_catalog(self):
        cell, panels = joins.evidence(live=False)
        self.assertEqual(_json(panels), (ROOT / "observations.json").read_bytes())
        summary = read("summary")
        self.assertEqual(summary["engineSha256"], joins.ENGINE)
        self.assertEqual(summary["panels"], read("observations"))
        self.assertEqual(read("coverage")["classroom"], summary["panels"])

        rows, facts = catalog.assemble(ROOT)
        prior = catalog._published(joins.batches.FROZEN)
        self.assertNotIn((1478, "sql"), prior)
        self.assertEqual(facts, {**prior, (1478, "sql"): cell})
        overview = catalog.export(rows)
        self.assertEqual(overview, (ROOT / "overview.csv").read_bytes())
        census = dict(catalog.summarize(rows), csvSha256=sha256(overview).hexdigest(),
                      evidenceNames=inventory.EVIDENCE)
        self.assertEqual(census, read("census"))
