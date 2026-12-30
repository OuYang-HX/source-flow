"""Offline only. No source-flow import or example execution."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from evaluation.quality.batch_parity import INPUT_SHA256, _digest, collect, corpus, score


class Row:
    def __init__(self, request):
        self.request = request

    def to_dict(self):
        file, start, end, kind = self.request
        return {"reason": "indeterminate" if start < end else "invalid_input",
                "answer": None, "diagnostics": [file, start, end, kind]}


class Stub:
    def __init__(self, files):
        self.files = files

    def decide(self, request):
        return Row(request)

    def decide_many(self, requests):
        return map(self.decide, requests)


class TestParity(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.a, self.b = (Path(folder.name) / x for x in ("a", "b"))
        collect(Stub, lambda *args: args, self.a)

    def compare(self, cls):
        collect(cls, lambda *args: args, self.b)
        return score(self.a, self.b)

    def test_plan(self):
        data = corpus()
        self.assertEqual(_digest(data), INPUT_SHA256)
        groups = data["groups"]
        self.assertEqual(groups["reverse"], groups["forward"][::-1])
        self.assertEqual(len(data["files"]), 10)
        for name, source in data["files"].items():
            tokens = [source.encode()[i:j].decode() for f, i, j in groups["forward"] if f == name]
            self.assertIn(tokens[0], ["3", '"arc"'])
            self.assertIn(tokens[2], ["side + 2", 'side + "!"'])
            self.assertEqual(tokens[1::2], ["side", "side", "offset"])
            self.assertEqual(tokens[4], "first + second")

    def test_unknown_is_only_parity(self):
        result = self.compare(Stub)
        self.assertTrue(result["equal"])
        self.assertEqual(result["status"][0]["forward/batch"], {"indeterminate": 60})
        self.assertEqual(result["status"][1]["invalid/single"], {"invalid_input": 10})

    def test_reverse(self):
        class Reverse(Stub):
            def decide_many(self, requests):
                return super().decide_many(requests[::-1])

        result = self.compare(Reverse)
        self.assertFalse(result["equal"])
        self.assertTrue(result["differences"])

    def test_single_and_batch_drift_together(self):
        class Drift(Stub):
            def decide(self, request):
                return Row((*request[:3], "changed"))

        self.assertFalse(self.compare(Drift)["equal"])

    def test_truncated_or_extra(self):
        for delta in (-1, 1):
            class Resize(Stub):
                def decide_many(self, requests):
                    changed = requests[:-1] if delta < 0 else requests + requests[:1]
                    return super().decide_many(changed)

            self.assertFalse(self.compare(Resize)["equal"])

    def test_matching_errors_fail(self):
        class Broken(Stub):
            def decide(self, request):
                raise ValueError("offline")

        self.compare(Broken)
        self.assertFalse(score(self.b, self.b)["equal"])

    def test_corrupt(self):
        report = json.loads(self.a.read_text())
        next(iter(report["values"].values()))["answer"] = {}
        self.b.write_text(json.dumps(report))
        with self.assertRaises(ValueError):
            score(self.a, self.b)
