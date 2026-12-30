"""Synthetic snapshots, decisions and clock only."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from evaluation.quality import chalk_cost as cost


class ChalkTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "raw"
        self.engine = "a" * 64
        self.jobs = [dict(id=k, file="C", source=k, start=0, end=1,
                          providers=[dict(file=p, source="中" + p, start=3, end=4)
                                     for p in names])
                     for k, names in zip("12", ["Z", "ZA"])]
        self.expected = {arm: {k: dict(value=[arm, k]) for k in "12"}
                         for arm in ("before", "after")}
        self.calls = []
        self.clock = 0
        self.drift = None

    def inspector(self, sources):
        key = sources["C"]
        names = "Z" if key == "1" else "ZA"
        self.assertEqual(sources, dict({p: "中" + p for p in names}, C=key))
        self.clock += 10
        first = None

        def decide(request):
            nonlocal first
            self.assertEqual((request.file, request.start, request.end, request.fact),
                             ("C", 0, 1, "finite_assertions"))
            options = dict(members="declared", loops="structured", integers="java32")
            arm = "before"
            if "providers" in request.contract:
                arm = "after"
                options["providers"] = [dict(file=p, start=3, end=4) for p in names]
            self.assertEqual(request.contract, options)
            if first is None:
                first = request
                self.calls.append((arm, key))
            else:
                self.assertIs(first, request)
            self.clock += int(key)

            def serialize():
                self.clock += 100
                if len(self.calls) == self.drift:
                    return dict(value=False)
                return self.expected[arm][key]
            return SimpleNamespace(to_dict=serialize)
        return SimpleNamespace(decide=decide)

    def measure(self):
        with patch.object(cost, "Inspector", self.inspector), \
             patch.object(cost, "engine_digest", return_value=self.engine), \
             patch.object(cost, "perf_counter_ns", lambda: self.clock):
            cost.measure(self.path, self.jobs)

    def report(self):
        return cost.summarize(self.path, self.jobs, self.expected, self.engine, {"one": ["1"]})

    def test_order_and_boundaries(self):
        self.measure()
        self.assertEqual(self.calls, [(arm, k) for i in range(24)
                                      for arm in (("after", "before") if i % 2 else ("before", "after"))
                                      for k in ("12" if i < 12 else "21")])
        groups = self.report()["groups"]
        self.assertEqual(groups["one"]["cold"]["beforeNs"], [11] * 24)
        self.assertEqual(groups["all"]["repeat"]["afterNs"], [3] * 24)

    def test_tampering(self):
        self.measure()
        original = deepcopy(self.jobs)
        self.jobs[1]["providers"][1]["source"] += "!"
        self.assertRaises(ValueError, self.report)
        self.jobs = original
        self.jobs[1]["providers"].reverse()
        self.assertRaises(ValueError, self.report)
        self.jobs[1]["providers"].reverse()
        data = json.loads(self.path.read_bytes())
        del data["checksum"]
        data["rows"][-1]["answersSha256"] = "0" * 64
        data["checksum"] = cost._digest(data)
        self.path.write_bytes(cost._compact(data))
        self.assertRaises(ValueError, self.report)

    def test_invalid_snapshot(self):
        for change in (dict(file="C"), dict(start=1), dict(end=True), dict(extra=1)):
            jobs = deepcopy(self.jobs)
            jobs[0]["providers"][0].update(change)
            self.assertRaises(ValueError, cost._metadata, jobs, self.engine)
        self.jobs[1]["id"] = "1"
        self.assertRaises(ValueError, self.measure)
        self.assertFalse(self.calls)

    def test_trial_drift(self):
        self.drift = 95
        self.assertRaisesRegex(ValueError, "different trial", self.measure)
        self.assertFalse(self.path.exists())
