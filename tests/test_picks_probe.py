"""Unrelated classroom example for the capture and grading protocol."""
import os
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from evaluation.quality import picks_probe as probe


def sample():
    source = ("def shine(s): return s\n"
              "def draw():\n    x=[]\n    z=shine(x)\n    return z\n")
    start = source.rindex("z")
    return dict(id="first", language="python", file="paper.py", source=source,
                start=start, end=start+1, group="regular", truth="must", left="x", right="z")


class PickProbeTests(unittest.TestCase):
    def test_correlation(self):
        cases = [sample()]
        points = probe._points(cases)
        packet = probe._capture(cases, points)
        old = probe._capture(cases, points, baseline=True)
        self.assertEqual(probe.legacy(packet), old)
        report = probe._score(cases, packet)
        self.assertEqual(report["positions"], 2)
        self.assertEqual(report["total"]["regular"]["before"]["unknown"], 1)
        self.assertEqual(report["total"]["regular"]["after"]["exact"], 1)
        self.assertEqual(report["total"]["queues"]["after"]["TP"], 1)

    def test_mismatch_and_scope(self):
        cases = [sample()]
        packet = probe._capture(cases, probe._points(cases))
        for field in ("sites", "edge", "pairs", "inputs", "source"):
            item = deepcopy(packet)
            answer = item["answers"]["first"][1]["answer"]
            fact = answer["facts"]["identities"]
            if field == "sites":
                item["anchors"]["first"].pop()
            if field == "edge":
                fact["returnLinks"][0]["calleeFile"] = "elsewhere.py"
            if field == "pairs":
                fact["pairs"].clear()
            if field == "inputs":
                fact["returnLinks"][0]["argumentByteOffset"]["end"] += 100
            if field == "source":
                answer["file"] = "other.py"
            with self.subTest(field=field), self.assertRaises(ValueError):
                probe._score(cases, item)

    def test_paired_timing(self):
        cases = [sample()]
        packet = probe._capture(cases, probe._points(cases))
        with patch.object(probe, "boards", return_value=cases):
            jobs, expected, groups = probe.workload(packet)
        with TemporaryDirectory() as folder:
            path = Path(folder) / "pairs"
            timer = probe.TIMER
            timer.measure(path, jobs)
            current = probe.cost.engine_digest()
            summary = timer.summarize(path, jobs, expected, current, groups)
            self.assertEqual(summary["pairs"], 24)
            with self.assertRaises(FileExistsError):
                timer.measure(path, jobs)
            corrupt = deepcopy(expected)
            corrupt["after"]["first"]["reason"] = "unsupported"
            with self.assertRaises(ValueError):
                timer.summarize(path, jobs, corrupt, current, groups)
            with self.assertRaises(ValueError):
                timer.summarize(path, jobs, expected, "0" * 64, groups)
            path.write_bytes(path.read_bytes() + b"\n")
            with self.assertRaises(ValueError):
                timer.summarize(path, jobs, expected, current, groups)

    def test_locator_when_provided(self):
        if not os.environ.get("BOOLEAN_LOCATOR_LIVE"):
            return
        cases = [sample()]
        self.assertEqual(probe._points(cases), probe._points(cases, os.environ["AST_GREP"]))
