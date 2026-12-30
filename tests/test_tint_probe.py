"""Transport exercises written independently of the registered SQL streams."""
from copy import deepcopy
import unittest

from evaluation.quality import tint_probe as probe


def samples():
    regular = ("IFNULL(NULL,8)", "2 + 5", "NULL", "2 NOT IN (4,NULL)", "IIF(0,4,9)")
    rows = []
    for index, (text, result) in enumerate(zip(regular + ("field",), (8, 7, None, None, 9, None))):
        guard = index == len(regular)
        rows.append(dict(source="SELECT " + text + ";", id="q" + str(index), file="drawing.sql",
                         language="sql", start=7, end=7 + len(text), family="sample", guard=guard,
                         expected=result, group="protection" if guard else "regular"))
    return rows


class ProbeChecks(unittest.TestCase):
    def test_comparison_and_replay(self):
        batch = samples()
        points = probe._points(batch)
        packet = probe._capture(batch, points)
        self.assertEqual(probe.legacy(packet), probe._capture(batch, points, baseline=True))
        out = probe._score(batch, packet)
        self.assertEqual(out["targets"], 6)
        self.assertGreater(out["positions"], out["targets"])
        self.assertEqual(out["total"]["regular"]["before"]["exact"], 2)
        self.assertEqual(out["total"]["regular"]["after"]["exact"], 5)
        self.assertEqual(out["total"]["protection"]["after"]["refused"], 1)
        changed = deepcopy(packet)
        changed["answers"]["q0"][1]["answer"]["facts"]["sql_logic"]["evidence"].pop()
        with self.assertRaises(ValueError):
            probe._score(batch, changed)

    def test_unselected_remains_in_denominator(self):
        expr = dict(samples()[1], end=8)
        self.assertEqual(expr["source"][7:8], "2")
        points = probe._points([expr])
        packet = probe._capture([expr], points)
        self.assertEqual(packet["answers"], {})
        self.assertEqual(probe._score([expr], packet)["total"]["regular"]["after"]["missed"], 1)
        points[expr["id"]].append([7, 8])
        with self.assertRaises(ValueError):
            probe._score([expr], packet)
