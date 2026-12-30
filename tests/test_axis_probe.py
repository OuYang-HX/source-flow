"""Exercise the observation protocol with independent decimal color marks."""
from copy import deepcopy
from tempfile import TemporaryDirectory
from pathlib import Path
import unittest
from unittest.mock import patch

from evaluation.quality import axis_probe as probe


def sketch():
    code = """def select(row, col):
    return row

def draw():
    sun=23
    sky=42
    tone=select(sun, sky)
    return tone
"""

    def span(word, last=False):
        pos = (code.rindex if last else code.index)(word)
        return [pos, pos+len(word)]

    start, end = span("tone", True)
    link = dict(index=0, call=span("select(sun, sky)"), formal=span("row"),
                argument=span("sun", True), returned=span("row", True))
    return dict(id="page", source=code, file="paper.py", language="python", group="regular",
                start=start, end=end, focus=span("42"), routes=[dict(terminal=span("23"), links=[link])])


class AxisReportTests(unittest.TestCase):
    def test_written_selector_spans(self):
        cases = [sketch()]
        points = probe._points(cases)
        packet = probe._capture(cases, points)
        self.assertEqual(probe.legacy(packet), probe._capture(cases, points, baseline=True))
        result = probe._score(cases, packet)
        totals = result["total"]["regular"]
        self.assertEqual((totals["before"]["unknown"], totals["after"]["correct"]), (1, 1))
        self.assertEqual((totals["before"]["fp"], totals["after"]["tn"]), (1, 1))
        cases[0]["routes"][0]["links"][0]["index"] = 1
        wrong = probe._score(cases, packet)["total"]["regular"]["after"]
        self.assertEqual((wrong["wrong"], wrong["extra_paths"], wrong["missing_paths"]), (1, 1, 1))
        bad = deepcopy(packet)
        bad["anchors"]["page"].pop()
        with self.assertRaises(ValueError):
            probe._score(cases, bad)
        fact = packet["answers"]["page"][1]["answer"]["facts"][probe.FACT]
        fact["paths"][0]["terminal"]["site"]["file"] = "else.py"
        with self.assertRaises(ValueError):
            probe._score(cases, packet)

    def test_cyclic_measurement(self):
        cases = [sketch()]
        packet = probe._capture(cases, probe._points(cases))
        with patch.object(probe, "boards", return_value=cases), TemporaryDirectory() as tmp:
            jobs, expected, groups = probe.workload(packet)
            path = Path(tmp) / "results.json"
            probe.TIMER.measure(path, jobs)
            engine = probe.cost.engine_digest()
            probe.TIMER.summarize(path, jobs, expected, engine, groups)
            jobs[0]["start"] -= 1
            with self.assertRaises(ValueError):
                probe.TIMER.summarize(path, jobs, expected, engine, groups)
