"""Calibration, holdout and independently supplied three-state truth labels."""
import unittest
from copy import deepcopy
from unittest.mock import patch

from evaluation.quality import operands_probe as probe, operands_study as study
from evaluation.quality.scaling import read


class OperandsProbe(unittest.TestCase):
    def test_identities_and_fixed_denominators(self):
        self.assertEqual(study.register(), read(probe.REGISTER))
        for name, size in zip(study.SETS, (300, 36, 330, 36, 24), strict=True):
            with self.subTest(name=name):
                rows = probe.boards(name)
                self.assertEqual(len(rows), size)
                self.assertEqual(sum(c["split"] == "heldout" for c in rows), size // 2)
                for current in rows:
                    item = probe.job(name, current)
                    for key in ("expected", "group", "split", "leaves", "family"):
                        self.assertNotIn(key, item)
                    if name == "layer":
                        for side in probe.SIDES:
                            self.assertNotIn("rows", item[side])

    def test_sql_change_to_false_need_not_change_passing(self):
        earlier = [None] * 27
        revised = earlier.copy()
        revised[2] = False
        row = dict(language="sql", before=dict(rows=earlier), after=dict(rows=revised))
        result = probe.truth(row)
        self.assertEqual((result["rows"], result["same"], result["different"], result["whereChanged"]),
                         (27, 26, 1, 0))
        self.assertEqual(result["first"], dict(inputs=[False, False, None], before=None, after=False))
        revised[7] = True
        self.assertEqual(probe.truth(row)["whereChanged"], 1)

    def test_argument_collection_emits_all_operands_before_labels(self):
        source = "def page(n): return mark(n*2, color(-n), 9)\n"
        case = dict(id="p", language="python", source=source)
        found = probe.points("motif", [case])
        selected = sorted(source[i:j] for _, _, i, j in found["p"])
        self.assertEqual(selected, sorted(["n*2", "color(-n)", "-n", "9"]))
        other = dict(case, start=1, end=3, expected="unknown")
        self.assertEqual(probe.points("motif", [other]), found)
        self.assertFalse(probe.located("motif", other, found))

    def test_missing_hits_remain_in_the_denominator(self):
        rows = [dict(id=k, family="f", language="cpp", split="heldout", group=group, expected=label,
                     start=1, end=2) for k, group, label in (("x", "regular", "mixed"),
                                                           ("y", "protection", "unknown"))]
        empty = {"x": [], "y": []}
        with patch.object(probe, "boards", return_value=rows), patch.object(probe, "points", return_value=empty):
            result = probe.score("charcoal", dict(anchors=deepcopy(empty), answers={}))
            for side in probe.SIDES:
                current = result["total"][side]
                self.assertEqual((current["missed"], current["FN"], current["guardFailures"]), (1, 1, 1))
