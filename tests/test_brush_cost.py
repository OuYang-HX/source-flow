"""Synthetic clocks and decisions only."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from evaluation.quality import brush_cost as cost


class BrushTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(dir=".")
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "raw"
        self.jobs = [dict(id=k, file="Exercise.java", source=k, start=0, end=1)
                     for k in "123"]
        self.engine = "a" * 64
        self.expected = {arm: {k: dict(value=int(k), arm=arm) for k in "123"}
                         for arm in ("before", "after")}
        self.calls = []
        self.clock = 0
        self.drift = None
        self.integers = False

    def inspector(self, sources):
        key = sources["Exercise.java"]
        self.clock += 7
        first = None

        def decide(request):
            nonlocal first
            self.assertEqual((request.file, request.start, request.end, request.fact),
                             ("Exercise.java", 0, 1, "finite_assertions"))
            arm = "before" if request.contract is None else "after"
            if arm == "after":
                expected = {"members": "declared", "loops": "structured"}
                if self.integers:
                    expected["integers"] = "java32"
                self.assertEqual(request.contract, expected)
            repeat = first is not None
            if repeat:
                self.assertIs(request, first)
            else:
                self.calls.append((arm, key))
                first = request
            pair = (len(self.calls) - 1) // 6
            self.clock += int(key) * (1 if arm == "before" else 2) + pair
            answer = dict(self.expected[arm][key])
            if self.drift in ((pair, repeat), (pair, None)):
                answer["value"] = True
            return SimpleNamespace(to_dict=lambda: answer)
        return SimpleNamespace(decide=decide)

    def measure(self):
        with patch.object(cost, "Inspector", self.inspector), \
             patch.object(cost, "engine_digest", return_value=self.engine), \
             patch.object(cost, "perf_counter_ns", lambda: self.clock):
            cost.measure(self.path, self.jobs, integers=self.integers)

    def report(self, **groups):
        return cost.summarize(self.path, self.jobs, self.expected, self.engine, groups, integers=self.integers)

    def test_explicit_width_has_its_own_evidence(self):
        self.integers = True
        self.measure()
        self.assertEqual(self.report()["contracts"]["after"]["integers"], "java32")
        self.integers = False
        with self.assertRaises(ValueError):
            self.report()
        with self.assertRaises(ValueError):
            cost._contracts(1)

    def test_schedule_and_totals(self):
        self.measure()
        calls = []
        for pair in range(24):
            offset = pair // 8
            order = "123"[offset:] + "123"[:offset]
            arms = ("after", "before") if pair % 2 else ("before", "after")
            calls.extend((arm, key) for arm in arms for key in order)
        self.assertEqual(self.calls, calls)
        groups = self.report(single=["2"], empty=[])["groups"]
        self.assertEqual(groups["all"]["cold"]["medianBeforeNs"], 61.5)
        self.assertEqual(groups["all"]["cold"]["p95AfterNs"], 99)
        repeat = groups["single"]["repeat"]
        self.assertEqual(repeat["beforeNs"], list(range(2, 26)))
        self.assertEqual(repeat["p95BeforeNs"], 24)
        self.assertEqual(repeat["medianAfterOverBefore"], (15 / 13 + 16 / 14) / 2)
        self.assertIsNone(groups["empty"]["cold"]["medianAfterOverBefore"])

    def test_resealed_corruption(self):
        self.measure()
        original = self.path.read_bytes()
        for mutate in (lambda d: d["rows"].pop(),
                       lambda d: d["rows"].__setitem__(1, d["rows"][0]),
                       lambda d: d["contracts"]["after"].update(loops="other"),
                       lambda d: d["rows"][0].update(pair=False),
                       lambda d: d["rows"][0].update(offset=0.0),
                       lambda d: d["rows"][1].update(answersSha256="f" * 64),
                       lambda d: d["rows"][1].update(engineSha256="f" * 64),
                       lambda d: d["rows"][1]["cold"].__setitem__(1, True),
                       lambda d: d["rows"][1]["repeat"].__setitem__(1, 1.0)):
            data = json.loads(original)
            del data["checksum"]
            mutate(data)
            data["checksum"] = cost._digest(data)
            self.path.write_bytes(cost._compact(data))
            with self.assertRaises(ValueError):
                self.report()

    def test_inputs(self):
        self.measure()
        for groups in (dict(all=[]), dict(g=["1", "1"]), dict(g=["4"])):
            with self.assertRaises(ValueError):
                self.report(**groups)
        self.expected["after"]["1"]["value"] = True
        with self.assertRaises(ValueError):
            self.report()

    def test_drift(self):
        for self.drift in ((0, True), (8, None)):
            self.calls.clear()
            with self.assertRaises(ValueError):
                self.measure()
            self.assertFalse(self.path.exists())
