"""Independent drawing snapshots with non-ASCII prefixes and a shared file name."""
from copy import deepcopy
from itertools import count
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from evaluation.quality import branch_cost as cost
from jstring import Inspector, Request


def _inputs():
    jobs, expected = [], {}
    for key, name in (("example:line", "width"), ("public:circle", "radius")):
        source = f"/* 色 */ class Canvas {{ int size(int {name}) {{ if ({name} > 0) return {name}; return 0; }} }}"
        start = source.encode().rindex(name.encode())
        end = start + len(name)
        file = "Canvas.java"
        jobs.append(dict(id=key, file=file, source=source, start=start, end=end))
        expected[key] = {fact: Inspector({file: source}).decide(
            Request(file, start, end, fact)).to_dict() for fact in cost._FACTS}
    return jobs, expected


class BranchCostTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "cost.json"
        self.jobs, self.expected = _inputs()
        self.engine = "a" * 64

    def validate(self):
        return cost._summarize(self.path, self.jobs, self.expected, self.engine, pairs=2)

    def test_pairs(self):
        with patch.object(cost, "engine_digest", return_value=self.engine), \
                patch.object(cost, "perf_counter_ns", side_effect=count()):
            cost.measure(self.path, self.jobs, pairs=2)
        raw = self.path.read_bytes()
        for token in (b"Canvas", b"width", b"radius", b"example:", b"public:", b"diagnostics", b'"answer"'):
            self.assertNotIn(token, raw)
        old, new = cost._FACTS
        self.assertEqual([row["fact"] for row in json.loads(raw)["rows"]], [old, new, new, old])
        groups = self.validate()["groups"]
        self.assertEqual(groups["all"]["cold"]["oldNs"], [2, 2])
        self.assertEqual(groups["all"]["repeat"]["newNs"], [2, 2])
        self.assertEqual(groups["solvedBoth"]["count"] + groups["other"]["count"], 2)
        with self.assertRaises(ValueError):
            cost.summarize(self.path, self.jobs, self.expected, self.engine)
        for jobs in (self.jobs[::-1], self.jobs * 2, [dict(self.jobs[0], start=4), self.jobs[1]]):
            with self.assertRaises(ValueError):
                cost._summarize(self.path, jobs, self.expected, self.engine, pairs=2)
        for field, value in (("reason", "changed"), ("answer", {"paint": True}),
                             ("diagnostics", ["changed"])):
            changed = deepcopy(self.expected)
            changed["example:line"][new][field] = value
            with self.assertRaises(ValueError):
                cost._summarize(self.path, self.jobs, changed, self.engine, pairs=2)

        def reject(change):
            data = json.loads(raw)
            change(data["rows"])
            del data["checksum"]
            data["checksum"] = cost._digest(data)
            self.path.write_bytes(cost._compact(data))
            with self.assertRaises(ValueError):
                self.validate()

        reject(lambda rows: rows.pop())
        reject(lambda rows: rows.reverse())
        reject(lambda rows: rows[0].update(fact=new))
        reject(lambda rows: rows[0].update(answersSha256="0" * 64))
        reject(lambda rows: rows[0]["repeat"].pop())
        for bad in (0, -1, True, 1.5, 2**63):
            reject(lambda rows: rows[0]["cold"].__setitem__(0, bad))

    def test_full_schedule_with_synthetic_times(self):
        def synthetic(jobs, fact):
            answers = [[j["id"], self.expected[j["id"]][fact]] for j in jobs]
            return dict(cold=[1, 4], repeat=[2, 6], answersSha256=cost._digest(answers))

        with patch.object(cost, "engine_digest", return_value=self.engine), \
                patch.object(cost, "_trial", side_effect=synthetic):
            cost.measure(self.path, self.jobs)
        result = cost.summarize(self.path, self.jobs, self.expected, self.engine)
        self.assertEqual(result["pairs"], 24)
        self.assertEqual(result["groups"]["all"]["repeat"]["oldNs"], [8] * 24)
        with self.assertRaises(ValueError):
            cost.summarize(self.path, self.jobs, self.expected, "b" * 64)

    def test_repeat_changed(self):
        with patch.object(cost, "Inspector") as inspector:
            first = self.expected["example:line"][cost._FACTS[0]]
            inspector.return_value.decide.return_value.to_dict.side_effect = [
                first, dict(first, diagnostics=["changed"])]
            with self.assertRaisesRegex(ValueError, "different repeat"):
                cost._trial(self.jobs, cost._FACTS[0])
            self.assertEqual(inspector.call_count, 1)
            self.assertEqual(inspector.return_value.decide.call_count, 2)
