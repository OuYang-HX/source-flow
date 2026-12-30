"""Calibration shapes are separate from the registered classroom answers."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from evaluation.quality import pigment_probe as probe


def card():
    code = ("class Poster {private boolean tint(int x){return x > 0;} "
            "void draw() {assert this.tint(4);}}")
    pos = code.index("assert ")
    p = code.index("private ")
    q = code.index("void draw")
    loc = dict(assertions=[[pos, code.index(";", pos)+1]], file="Poster.java",
               declarations=[[p, code.index("}", p)+1], [q, code.index("}", q)+1]],
               sha256=probe.sha256(code.encode()).hexdigest())
    case = dict(file="Poster.java", source=code, providers=[], parents=[])
    return {"image": case}, {"image": loc}


class PigmentChecks(unittest.TestCase):
    def test_receiver_and_positions(self):
        cases, points = card()
        answers = probe._capture(cases, points)
        self.assertEqual(probe.legacy({"primary": answers}),
                         {"primary": probe._capture(cases, points, baseline=True)})
        self.assertEqual(probe._helpers(answers), dict(positions=1, declarations=1))
        self.assertEqual(probe.brush_probe._sites(probe._plain(answers))["transitions"],
                         {"unknown/exclude": 1})
        altered = deepcopy(answers)
        fact = altered["after"]["image"][0]["answer"]["facts"][probe.FINITE]
        next(item for item in fact["evidence"] if item["role"] == "instance helper")["byteOffset"]["end"] -= 1
        with self.assertRaisesRegex(ValueError, "different helper"):
            probe._helpers(altered)

    def test_controls_and_timing(self):
        cases, points = card()
        answers = probe._capture(cases, points)
        loc = points["image"]
        lo, hi = loc["assertions"][0]
        job = dict(id="image", file=loc["file"], sha256=loc["sha256"], start=lo, end=hi,
                   providers=[], parents=[])
        files = {"image": {loc["file"]: cases["image"]["source"]}}
        expected = {arm: {"image": answers[arm]["image"][0]} for arm in probe.ARMS}
        cost = probe.cost
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "times.json"
            cost.measure(path, [job], files)
            cost.summarize(path, [job], expected, cost.engine_digest(), {"closed": ["image"]})
            job["end"] -= 1
            with self.assertRaises(ValueError):
                cost.summarize(path, [job], expected, cost.engine_digest(), {"closed": ["image"]})
        job["providers"] = [dict(file="Paint.java", start=6, end=11)]
        self.assertEqual(cost.contract(job, "before"), cost.contract(job, "after"))
