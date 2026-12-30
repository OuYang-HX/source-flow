"""Audit the frozen 0.34 records without scanning or executing the fixtures."""
from collections import Counter
import subprocess
import sys
import unittest

from evaluation.quality import boolean_cost, joins, logic, scaling

ROOT = logic.ROOT
RECEIPT = "9e02d3047da958aad6f569520249fbc43142791ec889b50d8cc73fa15bf78045"


def read(name):
    return scaling.read(ROOT / (name + ".json"))


class LogicRelease(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.receipt = read("verification34")

    def test_release_receipt(self):
        self.assertEqual(scaling.digest(ROOT / "verification34.json"), RECEIPT)
        stage = self.receipt["stage"]
        self.assertEqual(stage["currentEngineSha256"], logic.ENGINE)
        self.assertEqual((stage["success"], stage["testsRun"], stage["skipped"]), (True, 2684, 0))
        self.assertEqual([p["os"] for p in stage["platforms"]], ["Linux", "Linux", "Windows"])
        self.assertEqual(len(self.receipt["experiments"]), 79)
        for name, checksum in self.receipt["experiments"].items():
            self.assertEqual(scaling.digest(scaling.HERE.parents[1] / name), checksum, name)

    def test_historical_comparison(self):
        self.assertEqual(scaling.digest(ROOT / "direct34.json"),
                         self.receipt["matchingHashes"]["direct34-booleanengine"])
        diff = read("direct34")
        self.assertEqual((diff["before"], diff["after"]), (joins.ENGINE, logic.ENGINE))
        self.assertEqual(diff["files"], 321)
        self.assertEqual(sum(map(len, diff["evidence"].values())), 321)
        self.assertFalse(any(r["changes"] for r in diff["calls"].values()))
        self.assertFalse(any(r["changed"] for r in diff["sites"].values()))

    def test_raw_timings(self):
        packets = [read("pr34-" + suffix) for suffix in "abcdefgh"]
        self.assertEqual(scaling.benchmark_times(packets), self.receipt["pr"])
        self.assertEqual(boolean_cost.summarize(read("kernel34")), read("kernel34-stats"))

    def test_archived_diagnostics(self):
        digest = scaling.digest(ROOT / "observations.json")
        self.assertEqual(digest, self.receipt["matchingHashes"]["logic-logicproof"])
        panels = read("observations")
        summary = read("summary")
        self.assertEqual(summary["engineSha256"], logic.ENGINE)
        self.assertEqual(summary["evidence"], {"observations.json": digest})
        self.assertEqual(summary["panels"], panels)
        score = read("score")
        self.assertEqual(panels["registered"], score)
        self.assertEqual((score["passed"], score["total"], score["errors"]), (423, 453, {"incorrect": 30}))

        # The registered oracle is exercised separately in test_boolean_transfer.
        forward, reverse = (logic._load(key) for key in ("forward", "reverse"))
        for run, direction in ((forward, False), (reverse, True)):
            self.assertEqual((run["engine"], run["panel"], run["reverse"]),
                             (logic.ENGINE, logic.trial.LOCK, direction))
        answers = {}
        for x, y in zip(forward["entries"], reversed(reverse["entries"]), strict=True):
            self.assertEqual(x["id"], y["id"])
            answer = x["replies"][0]
            for record in (x, y):
                self.assertEqual(record["replies"], [answer, answer])
                self.assertEqual(record["after"], record["replies"])
            answers[x["id"]] = answer
        metrics = panels["comparison"]
        self.assertEqual(len(answers), metrics["sites"])
        self.assertEqual(metrics["sites"], score["total"])
        failures = metrics["failures"]
        self.assertEqual(len(failures), score["errors"]["incorrect"])
        self.assertEqual(len({row["id"] for row in failures}), len(failures))
        for row in failures:
            answer = answers[row["id"]]
            self.assertEqual(logic.classification(answer), row["actual"])
            fact = answer.get("facts", {}).get(logic.trial.FACT, {})
            self.assertEqual(fact.get("reasons", []), row["reasons"])

    def test_candidate_queue(self):
        metrics = read("observations")["comparison"]
        anchors, candidates = logic._load("hits"), logic._load("candidate")
        self.assertEqual(len(anchors), metrics["sites"])
        spans = Counter((key.split("/", 1)[0], a["start"], a["end"])
                        for key, hits in anchors.items() for a in hits)
        self.assertEqual(spans, Counter((r["id"], *r["span"]) for r in candidates))
        self.assertEqual(len(spans), metrics["raw"])
        states = Counter(logic.classification(r["answer"]) for r in candidates)
        self.assertEqual(states, metrics["states"])
        queue = sum(map(Counter, metrics["languages"].values()), Counter())
        self.assertEqual(queue, metrics["queue"])
        decisions = Counter()
        for key, count in queue.items():
            decisions[key.split("/")[1]] += count
        self.assertEqual(decisions["drop"], states["mixed"])
        self.assertEqual(decisions["keep"], metrics["kept"])
        self.assertEqual(decisions["keep"] + decisions["drop"], len(candidates))
        self.assertEqual(sum(decisions.values()) - queue["unlabelled/keep"], metrics["sites"])

    def test_reject_corrupt_candidate(self):
        row = {"id": "1", "file": "a.java", "language": "java", "source": "x"}
        anchor = dict(start=0, end=1, anchor_start=0, anchor_end=1, rule="drawing-boolean-java")
        item = dict(id="1", span=[0, 1], answer={"error": "ValueError"})
        logic._audit_record(row, anchor, item)
        with self.assertRaisesRegex(ValueError, "candidate mismatch"):
            logic._audit_record(row, anchor, dict(item, span=[0, 2]))
        with self.assertRaisesRegex(ValueError, "uncategorized collector error"):
            logic._audit_record(row, anchor, dict(item, answer={"error": "RuntimeError"}))

    def test_drawing_verifiers(self):
        directory = scaling.HERE / "drawing-pr"

        def verify(path):
            return subprocess.check_output([sys.executable, "-B", "-X", "utf8", "verify.py"],
                                           cwd=path, encoding="utf8")

        hits, header, *rows = verify(directory).splitlines()
        self.assertEqual(hits, "246 hits")
        self.assertEqual(header, "case median_full_over_edit edit_wins faster")
        self.assertEqual(len(rows), 16)
        self.assertEqual(sum(row.endswith(" True") for row in rows), 9)
        audit = directory / "audit"
        self.assertEqual(verify(audit), (audit / "summary.txt").read_text(encoding="utf8"))
