"""Check the adapter with separate miniature Java integer exercises."""
from copy import deepcopy
import unittest

from evaluation.quality import ruler_probe as probe


def _case(key, expr, values, guard):
    source = "class Paint { long f(byte x) { int a=x+2147483647; long b=a+2L; return " + expr + "; } }"
    start = source.rindex(expr)
    return dict(id=key, file="Paint.java", language="java", group="protection" if guard else "regular",
                start=start, end=start+len(expr), family="hand", guard=guard, source=source,
                inputs=256, reached=256, storage="long", values=values)


def samples():
    return [_case("pair", "b-x", [-2147483647, 2147483649], False),
            _case("last", "b-a", [2], True)]


def _capture(cases):
    return dict(anchors=probe._points(cases), answers={c["id"]: probe._ask(c, False) for c in cases})


class RulerProbeTests(unittest.TestCase):
    def test_promotion_and_edge(self):
        cases = samples()
        packet = _capture(cases)
        out = probe._current(cases, packet)
        self.assertEqual(out["inputs"], 512)
        self.assertEqual((out["targets"], out["positions"]), (2, 6))
        for scores in out["total"].values():
            self.assertEqual(scores["after"]["strictSuccess"], 1)
            self.assertEqual(scores["after"]["valuesExclude"], 0)
            self.assertEqual(scores["after"]["invalid"], 0)
        saved = dict(packet, history=packet["answers"])
        self.assertEqual(probe.legacy(saved)["answers"], {c["id"]: probe._ask(c, True) for c in cases})

    def test_incomplete_coverage_is_visible(self):
        cases = samples()
        packet = _capture(cases)
        changed = deepcopy(packet)
        changed["answers"]["pair"][1]["answer"]["facts"][probe.FACT]["values"] = [2147483649]
        result = probe._current(cases, changed)["total"]["regular"]
        self.assertEqual(result["after"]["valuesExclude"], 1)
        self.assertEqual(result["after"]["strictSuccess"], 0)
        changed = deepcopy(packet)
        changed["answers"]["pair"][1]["answer"]["line"] += 1
        self.assertEqual(probe._current(cases, changed)["total"]["regular"]["after"]["invalid"], 1)

    def test_no_match_and_dropped_record(self):
        cases = samples()
        bad = _capture(cases)
        bad["answers"].pop("pair")
        with self.assertRaises(ValueError):
            probe._current(cases, bad)
        cases[0]["end"] -= 2
        result = probe._current(cases, bad)["total"]["regular"]
        self.assertEqual(result["size"], 1)
        self.assertEqual(result["after"]["missed"], 1)
