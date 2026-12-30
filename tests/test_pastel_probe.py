"""Exercise the observation protocol with independent decimal color marks."""
from copy import deepcopy
from tempfile import TemporaryDirectory
from pathlib import Path
import unittest
from unittest.mock import patch

from evaluation.quality import pastel_probe as probe


def sketch():
    code = """def ink(x:int, y:int) -> int:
    return x

def take(m:int,n:int) -> int:
    return ink(n,m)

def work(a:bool, b:bool):
    sun=21
    moon=43
    keep=take(sun, moon)
    stroke(keep)
    if a:
        seal(sun)
    if b:
        keep=sun
    finish(keep)
"""

    def span(word):
        pos = code.encode().index(word.encode())
        return dict(start=pos, end=pos+len(word))

    selected = dict(start=code.index("def work"), end=len(code.rstrip()))
    inputs = dict(tickets=[span("21"), span("43")], phase="exit", initial=0, allowed=[0, 1],
                  events=[dict(span("stroke(keep)"), next=[2, 2, 2]),
                          dict(span("seal(sun)"), next=[1, 1, 1]),
                          dict(span("finish(keep)"), next=[1, 1, 1])])
    return dict(id="page", source=code, file="paper.py", language="python", group="regular",
                rows=[[0, 1], [1, 2], [1, 1], [1, 2]], contract=inputs, **selected)


class PastelReportTests(unittest.TestCase):
    def test_choice_and_source_locations(self):
        cases = [sketch()]
        points = probe._points(cases)
        packet = probe._capture(cases, points)
        self.assertEqual(probe.legacy(packet), probe._capture(cases, points, baseline=True))
        result = probe._score(cases, packet)
        self.assertEqual(result["edges"], {"before": 0, "after": 2})
        self.assertEqual(result["positions"], 3)
        self.assertEqual(result["total"]["regular"]["after"]["exact"], 1)
        self.assertEqual(probe.project(result), [])
        self.assertTrue(0 < result["checkedWitnesses"] <= 4)
        self.assertEqual(result["witnessDifferences"], [])
        changed = deepcopy(cases)
        changed[0]["rows"].reverse()
        wrong = probe._score(changed, packet)
        self.assertTrue(wrong["witnessDifferences"])
        bad = deepcopy(packet)
        bad["anchors"]["page"].pop()
        with self.assertRaises(ValueError):
            probe._score(cases, bad)
        bad = deepcopy(packet)
        fact = bad["answers"]["page"][1]["answer"]["facts"]["alias_events"]
        write = next(w for s in fact["slots"] for w in s["writes"] if "returnLink" in w)
        write["returnLink"]["forwarded"][0]["parameterIndex"] = 1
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
