"""The old direct count and the mandatory call criterion ask different questions."""
from copy import deepcopy
import unittest

from evaluation.quality import ivory_probe as probe


def board(key, body, result, rows):
    entry = "def draw(b):\n    "+body
    component = "def tile(): pass"
    text = entry+"\n\ndef shade(b):\n    if b: tile()\n\n"+component+"\n"
    start = text.index(component)
    return dict(id=key, family=key, language="python", split="calibration", inputs=1,
                group="protection" if rows is None else "regular", expected=result, rows=rows,
                sources={"ink.py": text}, caller=["ink.py", 0, len(entry)],
                target=["ink.py", start, start+len(component)])


class MandatoryScoring(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = [board("branch", "if b: tile()", "some", [1]),
                     board("helper", "shade(b)\n    shade(not b)", "all", [0, 1]),
                     board("absent", "shade(False)", "none", []),
                     board("missing", "absent()", "unknown", None)]
        cls.points = probe.base._points(cls.cases)
        cls.packet = probe._capture(cls.cases, cls.points)

    def test_proxy_and_full_answer(self):
        self.assertEqual(probe.legacy(self.packet), probe._capture(self.cases, self.points, baseline=True))
        item = probe._score(self.cases, self.packet)["total"]
        self.assertEqual((item["before"]["FP"], item["before"]["FN"]), (1, 1))
        self.assertEqual(item["after"], dict(exact=3, wrong=0, unknown=0, missed=0, TP=1, TN=2, FP=0, FN=0,
                                             refused=1, guardFailures=0))

    def test_wrong_input_and_incomplete_site_union_are_not_exact(self):
        for defect in ("input", "site"):
            packet = deepcopy(self.packet)
            answer = packet["answers"]["branch"][1]
            if defect == "input":
                answer["requiredRows"] = [0]
            else:
                answer["sites"] = []
            self.assertEqual(probe._score(self.cases, packet)["total"]["after"]["wrong"], 1)
