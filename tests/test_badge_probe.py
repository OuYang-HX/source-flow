"""Exercise the observation protocol with independent decimal color marks."""
from copy import deepcopy
from tempfile import TemporaryDirectory
from pathlib import Path
import unittest
from unittest.mock import patch

from evaluation.quality import badge_probe as probe


def sketch():
    code = """def ink(x:int, y:int) -> int:
    return x

def work(a:bool, b:bool):
    sun=21
    moon=43
    keep=ink(sun, moon)
    if a:
        prepare(sun)
    if b:
        keep=moon
    press(keep)
"""

    def span(word):
        pos = code.encode().index(word.encode())
        return dict(start=pos, end=pos+len(word))

    selected = span("press(keep)")
    inputs = dict(tickets=[span("21"), span("43")], phase="after", initial=0, allowed=[0, 1],
                  events=[dict(span("prepare(sun)"), next=[1, 1, 1]), dict(selected, next=[2, 1, 2])])
    return dict(id="page", source=code, file="paper.py", language="python", group="regular",
                rows=[[2, 0], [0, 2], [1, 0], [1, 2]], contract=inputs, **selected)


class BadgeReportTests(unittest.TestCase):
    def test_choice_and_source_locations(self):
        cases = [sketch()]
        points = probe._points(cases)
        packet = probe._capture(cases, points)
        self.assertEqual(probe.legacy(packet), probe._capture(cases, points, baseline=True))
        result = probe._score(cases, packet)
        self.assertEqual(result["edges"], {"before": 0, "after": 1})
        self.assertEqual(result["positions"], 3)
        self.assertEqual(result["total"]["regular"]["after"]["exact"], 1)
        self.assertEqual(probe.project(result), [])
        self.assertEqual((result["checkedWitnesses"], result["witnessDifferences"]), (4, []))
        changed = deepcopy(cases)
        changed[0]["rows"].reverse()
        wrong = probe._score(changed, packet)
        self.assertEqual(len(wrong["witnessDifferences"]), 4)
        bad = deepcopy(packet)
        bad["anchors"]["page"].pop()
        with self.assertRaises(ValueError):
            probe._score(cases, bad)
        bad = deepcopy(packet)
        fact = bad["answers"]["page"][1]["answer"]["facts"]["alias_events"]
        write = next(w for s in fact["slots"] for w in s["writes"] if "returnLink" in w)
        write["returnLink"]["parameterIndex"] = -1
        with self.assertRaises(ValueError):
            probe._score(cases, bad)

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
