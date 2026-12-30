"""Exercise the observation protocol with independent decimal color marks."""
from copy import deepcopy
from tempfile import TemporaryDirectory
from pathlib import Path
import unittest
from unittest.mock import patch

from evaluation.quality import gouache_probe as probe


def sketch():
    text = """def art(blue: bool, light: bool):
    if light: return
    if blue: ink()
    if blue and not light: paint()
"""
    point = text.index("ink()")
    end = len(text.rstrip().encode())
    return dict(id="paper", source=text, file="paint.py", language="python", group="regular",
                start=text.index("if blue and"), end=end,
                contract=dict(phase="before", initial=0, allowed=[1],
                              events=[dict(start=point, end=point+5, next=[1, 1])]),
                rows=[dict(state=0, condition=False), None, dict(state=1, condition=True), None])


class GouacheReportTests(unittest.TestCase):
    def test_joint_distribution(self):
        cases = [sketch()]
        points = probe._points(cases)
        packet = probe._capture(cases, points)
        self.assertEqual(probe.legacy(packet), probe._capture(cases, points, baseline=True))
        result = probe._score(cases, packet)
        self.assertEqual((result["positions"], result["targets"], result["witnesses"]), (3, 1, 2))
        stats = result["total"]["regular"]
        self.assertEqual((stats["before"]["unknown"], stats["after"]["exact"]), (1, 1))
        self.assertEqual(probe.project(result), [])
        modified = deepcopy(packet)
        modified["answers"]["paper"][1]["answer"]["facts"][probe.FACT]["witnesses"][0]["condition"] = None
        self.assertEqual(probe._score(cases, modified)["total"]["regular"]["after"]["wrong"], 1)
        modified = deepcopy(packet)
        modified["anchors"]["paper"].pop()
        with self.assertRaises(ValueError):
            probe._score(cases, modified)
        modified = deepcopy(packet)
        modified["answers"]["paper"][1]["answer"]["facts"][probe.FACT]["conditionSite"]["block"] = 0
        with self.assertRaises(ValueError):
            probe._score(cases, modified)

    def test_cyclic_measurement(self):
        cases = [sketch()]
        packet = probe._capture(cases, probe._points(cases))
        with patch.object(probe, "boards", return_value=cases), TemporaryDirectory() as tmp:
            jobs, expected, groups = probe.workload(packet)
            path = Path(tmp) / "results.json"
            probe.TIMER.measure(path, jobs)
            engine = probe.cost.engine_digest()
            probe.TIMER.summarize(path, jobs, expected, engine, groups)
            jobs[0]["contract"]["initial"] = 1
            with self.assertRaises(ValueError):
                probe.TIMER.summarize(path, jobs, expected, engine, groups)
