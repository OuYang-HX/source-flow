"""Verify by factoring each prefix into independent index dependency trees."""
import json
from math import prod
from pathlib import Path
import unittest

from evaluation.quality.drawing_degree import SHAPES, LANGUAGES, frozen, registration


def prefix_count(prefix, n):
    children = {}
    roots = []
    for letter, bound in zip("abcdef", prefix):
        key = bound[-1]
        if key in "abcdef":
            children.setdefault(key, []).append((letter, len(bound)-1))
        else:
            roots.append((letter, (n if key == "n" else int(key)) + len(bound)-1))

    def count(letter, size):
        return sum(prod(count(child, i+offset) for child, offset in children.get(letter, []))
                   for i in range(size))

    return prod(count(*root) for root in roots)


class DrawingDegree(unittest.TestCase):
    def test_registration(self):
        path = Path(__file__).resolve().parents[1] / "evaluation/quality/results/drawing_degree/registration.json"
        self.assertEqual(registration(), json.loads(path.read_text()))

    def test_board(self):
        rows = frozen()
        self.assertEqual(len(rows), 240)
        self.assertEqual(len({r["id"] for r in rows}), 240)
        self.assertEqual(len({s[0] for s in SHAPES}), 24)
        for i, (shape, degree, budget, _) in enumerate(SHAPES):
            bounds = shape.split()
            values = [sum(prefix_count(bounds[:j], n) for j in range(1, len(bounds)+1))
                      for n in range(8)]
            diff = values
            for _ in range(degree):
                diff = [b-a for a,b in zip(diff, diff[1:])]
            self.assertEqual(len(set(diff)), 1)
            if degree:
                self.assertGreater(diff[0], 0)
            block = rows[10*i:10*i+10]
            self.assertEqual({r["language"] for r in block}, set(LANGUAGES))
            for r in block:
                self.assertEqual((r["degree"], r["maxDegree"], r["totals"]),
                                 (degree, budget, values))
                loop = r["source"].encode()[r["start"]:r["end"]]
                self.assertTrue(loop.startswith(b"for"))
                self.assertEqual(loop.count(b"for"), len(bounds))
                self.assertTrue(loop.endswith(b"pass" if r["language"] == "python"
                                              else b"}"*len(bounds)))
                self.assertEqual(r["source"].encode()[r["end"]:][:1], b"\n")
