"""Independent synthetic requests, answers and clock."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from evaluation.quality import tiles_cost as cost


class TilesTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(dir=".")
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "raw"
        self.jobs = [dict(id=k, file="X.java", source=k + "é", start=1, end=3,
                          contract={"opaque": [k]}) for k in "123"]
        self.engine = "a" * 64
        self.expected = {arm: {k: dict(arm=arm, details=[int(k)]) for k in "123"}
                         for arm in ("before", "after")}
        self.calls = []
        self.clock = 0
        self.drift = None

    def request(self, *args):
        self.clock += 100
        self.assertEqual(args[:4], ("X.java", 1, 3, "sequence_state"))
        return args

    def inspector(self, sources):
        self.clock += 7
        key = sources["X.java"][0]
        first = None

        def decide(req):
            nonlocal first
            arm = "before" if len(req) == 4 else "after"
            if arm == "after":
                self.assertEqual(req[4:], ({"opaque": [key]},))
            repeat = first is not None
            if repeat:
                self.assertIs(req, first)
            else:
                first = req
                self.calls.append((arm, key))
            self.clock += int(key) * (1 if arm == "before" else 2)

            def serialize():
                self.clock += 100
                if self.drift in ((len(self.calls), repeat), (len(self.calls), None)):
                    return dict(arm=arm, details=[True])
                return self.expected[arm][key]
            return SimpleNamespace(to_dict=serialize)
        return SimpleNamespace(decide=decide)

    def measure(self):
        with patch.multiple(cost, Inspector=self.inspector, Request=self.request,
                            engine_digest=lambda: self.engine, perf_counter_ns=lambda: self.clock):
            cost.measure(self.path, self.jobs)

    def report(self, **groups):
        return cost.summarize(self.path, self.jobs, self.expected, self.engine, groups)

    def test_schedule_and_boundaries(self):
        self.measure()
        calls = []
        for i in range(24):
            offset = i // 8
            arms = ("after", "before") if i % 2 else ("before", "after")
            calls.extend((a, k) for a in arms for k in "123"[offset:] + "123"[:offset])
        self.assertEqual(self.calls, calls)
        groups = self.report(one=["2"])["groups"]
        self.assertEqual(groups["all"]["cold"]["beforeNs"], [27] * 24)
        self.assertEqual(groups["one"]["repeat"]["afterNs"], [4] * 24)
        with self.assertRaises(FileExistsError):
            self.measure()

    def test_evidence(self):
        self.measure()
        original = self.path.read_bytes()
        for change in (dict(pair=False), dict(offset=0.0), dict(arm="after"),
                       dict(engineSha256="b" * 64), dict(answersSha256="c" * 64),
                       dict(cold=[1, 2]), dict(repeat=[True, 2, 3]), dict(extra=1)):
            data = json.loads(original)
            del data["checksum"]
            data["rows"][0].update(change)
            data["checksum"] = cost._digest(data)
            self.path.write_bytes(cost._compact(data))
            with self.assertRaises(ValueError):
                self.report()

    def test_inputs(self):
        self.measure()
        for groups in (dict(all=[]), dict(g=["1", "1"]), dict(g=["4"])):
            with self.assertRaises(ValueError):
                self.report(**groups)
        for change in (dict(source="4é"), dict(start=2), dict(extra=1), dict(id="2"),
                       dict(contract=None), dict(contract={"opaque": ["2"]})):
            with patch.dict(self.jobs[0], change), self.assertRaises(ValueError):
                self.report()
        self.expected["after"]["1"]["details"] = [True]
        with self.assertRaises(ValueError):
            self.report()

    def test_drift(self):
        for self.drift in ((1, True), (7, None)):
            self.calls.clear()
            with self.assertRaises(ValueError):
                self.measure()
            self.assertFalse(self.path.exists())
