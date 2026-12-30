"""Offline reconstruction of the same-base report and all three output trials."""
from copy import deepcopy
import gzip
from hashlib import sha256
import json
import unittest

from evaluation.quality import (assertion_study, branch_study, graph_study, prepared_study as trial,
                                scaling, stable_study, transfer_study)
from evaluation.quality.replay import _json
from evaluation.quality.scaling import digest, read

ROOT = trial.ROOT
RECEIPT = "0812b39af794569bce83d874bd6de483eb7bf92662dd5ccdc6f468737fcc0eb8"


class PreparedReleaseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.packet = read(ROOT / "verification44.json")
        cls.results = trial.timings()

    def test_records(self):
        self.assertEqual(digest(ROOT / "verification44.json"), RECEIPT)
        for name, key in self.packet["experiments"].items():
            self.assertEqual(digest(scaling.HERE.parents[1] / name), key, name)
        self.assertEqual(self.packet["engineTree"], "2116282a07beb8d43b9495aec26ebb1cea43fd89")
        for packet, n in ((self.packet["previous"], 3065), (self.packet, 3069)):
            stage = packet["stage"]
            self.assertEqual([row["os"] for row in stage["platforms"]], ["Linux", "Linux", "Windows"])
            self.assertEqual((stage["testsRun"], stage["success"], stage["skipped"]), (n, True, 0))
        self.assertEqual(self.packet["stage"]["currentEngineSha256"], trial.ENGINE)
        self.assertEqual(self.packet["stage"]["tree"], "e53035359f4211df0473917404f19f392352033e")

    def test_every_trial(self):
        for key, summary in self.results.items():
            self.assertEqual(summary, read(ROOT / key))
        for host in trial.HOSTS:
            for key, row in self.results["timings.json"][host]["review"].items():
                self.assertEqual(row["rounds"], 64)
                self.assertEqual(row["matching"], key != "fallback")
            sizes = self.results["modes.json"][host]["cases"]
            self.assertEqual([row["items"] for row in sizes], [32, 512, 2048, 8192])
            self.assertEqual([row["output"]["pages"] for row in sizes], [1, 1, 4, 15])
            self.assertEqual(sizes[-1]["output"]["bytes"], 927862)
        values = [read(ROOT / f"pr44-{k}.json") for k in "abcdefgh"]
        self.assertEqual(scaling.benchmark_times(values), self.packet["pr"])

    def test_cache_and_review_totals_match(self):
        reference = trial.baseline()
        raw = gzip.decompress((ROOT / "linux-a-pairs.jsonl.gz").read_bytes())
        rows = [json.loads(line) for line in raw.splitlines()]
        rows[0]["B"]["calls"][1]["stats"]["cacheHits"] += 1
        edited = b"".join((trial.series.encode(r) + "\n").encode() for r in rows)
        with self.assertRaisesRegex(ValueError, "analysis counts"):
            trial._review(edited, reference)
        with self.assertRaises(ValueError):
            trial._review(raw.split(b"\n", 1)[1], reference)

    def test_no_pooling_between_trials(self):
        final = read(ROOT / "linux-a-modes.json")
        with self.assertRaises(ValueError):
            trial._pages(final, 1)
        partial = deepcopy(final)
        partial["cases"][-1]["pairs"].pop()
        with self.assertRaisesRegex(ValueError, "pair count"):
            trial._pages(partial, 2)

    def test_earlier_predictions_and_untimed_outputs(self):
        diff = read(ROOT / "prior44.json")
        self.assertEqual((diff["before"], diff["after"]), (branch_study.ENGINE, trial.ENGINE))
        self.assertEqual(sum(map(len, diff["evidence"].values())), 323)
        self.assertFalse(any(v["changes"] for v in diff["calls"].values()))
        self.assertFalse(any(v["changed"] for v in diff["sites"].values()))
        first = read(ROOT / "pre44.json")
        middle = read(ROOT / "middle44.json")
        self.assertEqual(middle["before"], first["after"])
        self.assertEqual((middle["after"], first["before"]), (trial.ENGINE, branch_study.ENGINE))
        self.assertEqual(middle["evidence"], diff["evidence"])
        for row in (first, middle):
            self.assertEqual(row["files"], 323)
            self.assertFalse(any(v["changes"] for v in row["calls"].values()))
            self.assertFalse(any(v["changed"] for v in row["sites"].values()))
        for tag, module in (("39", transfer_study), ("40", graph_study), ("41", assertion_study),
                            ("42", stable_study), ("43", branch_study)):
            for name, sha in self.packet["protected"][tag].items():
                if name == "summary.json":
                    original = read(module.ROOT / name)
                    original["engineSha256"] = trial.ENGINE
                    self.assertEqual(sha256(_json(original)).hexdigest(), sha)
                else:
                    self.assertEqual(digest(module.ROOT / name), sha)
