"""Miniature modules verify the relationship oracle without opening registered labels."""
from copy import deepcopy
import unittest

from evaluation.quality import chapter_probe as p


def example(key="draw", unknown=False):
    main = "def line(n): return ink(n)" + (" + extra(n)" if unknown else "")
    bare = "def ink(n): return n"
    code = "# café\n" + bare + "\n" + main + "\n"

    def span(text):
        start = code.encode().index(text.encode())
        return ["pen.py", start, start + len(text.encode())]

    start = code.encode().rindex(b"ink(n)")
    sites = [dict(span=["pen.py", start, start + 6], target=span(bare))]
    if unknown:
        sites.append(dict(span=span("extra(n)"), target=None))
    return dict(id=key, language="python", sources={"pen.py": code}, caller=span(main),
                documented=[span(bare)] if unknown else [], sites=sites,
                group="protection" if unknown else "regular", split="calibration")


class ChapterProbeTests(unittest.TestCase):
    def setUp(self):
        self.rows = [example(), example("guard", True)]
        points = p._points(self.rows)
        self.packet = p._capture(self.rows, points)

    def test_proxy_and_answer(self):
        score = p._score(self.rows, self.packet)
        self.assertEqual((score["positions"], score["targets"], score["calls"]), (4, 2, 3))
        self.assertEqual(score["total"]["regular"]["before"]["FN"], 1)
        self.assertEqual(score["total"]["regular"]["after"]["TP"], 1)
        self.assertEqual(score["total"]["protection"]["after"]["refused"], 1)
        self.assertFalse(p.project(score))
        self.assertEqual(p.legacy(self.packet), p._capture(self.rows, p._points(self.rows), True))

    def test_wrong_location_or_role_fails(self):
        wrong = deepcopy(self.packet)
        wrong["answers"]["draw"][1]["sites"][0]["role"] = "documented"
        self.assertEqual(p._score(self.rows, wrong)["total"]["regular"]["after"]["wrong"], 1)
        wrong["answers"]["draw"][1]["sites"][0]["target"]["byteOffset"]["start"] += 1
        with self.assertRaises(ValueError):
            p._score(self.rows, wrong)

    def test_no_labels_in_workload(self):
        row = example()
        job = p._job(row)
        self.assertFalse(set(job) & {"sites", "split", "group"})
        row["sites"].clear()
        self.assertEqual(job, p._job(row))

    def test_missing_hit_retains_denominator(self):
        self.rows[0]["caller"][1] += 1
        packet = p._capture(self.rows, self.packet["anchors"])
        row = p._score(self.rows, packet)["total"]["regular"]["after"]
        self.assertEqual((row["total"], row["missed"], row["FN"]), (1, 1, 1))
