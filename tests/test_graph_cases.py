import hashlib
import unittest
from collections import Counter

from evaluation.quality import graph_cases as g


class Registration(unittest.TestCase):
    def test_registration(self):
        self.assertEqual(hashlib.sha256(g.DEST.read_bytes()).hexdigest(),
                         "425b26ec546b6b09caff070f44d280a67970e21a7776c9331414de9735ec95a9")
        self.assertEqual(g.DEST.read_bytes(), g.encoded())
        cases = g.frozen()
        self.assertEqual(cases, g.fixtures())
        self.assertEqual(len(set(c["id"] for c in cases)), 70)
        self.assertEqual(len(set(c["language"] for c in cases)), 10)
        self.assertEqual(set(Counter(c["language"] for c in cases).values()), {7})

    def test_counts(self):
        expected = [(1,1,0,[4,4]), (1,1,0,[3,4]), (1,1,0,[4,5]),
                    (4,4,0,[4]*8), (0,4,4,[4]*8), (2,2,0,[4]*4)]
        for case in g.frozen():
            with self.subTest(case=case["id"]):
                size = len(case["source"].encode())
                def span(s):
                    self.assertTrue(0 <= s["start"] < s["end"] <= size)
                    return s["start"], s["end"]
                entry = span(case["entry"])
                self.assertGreater(entry, span(case["receiver"]))
                n = int(case["id"][-2:])
                if n == 7:
                    self.assertEqual(case["group"], "guard")
                    self.assertNotIn("routes", case)
                    continue
                self.assertEqual(case["group"], "score")
                a,b,c,lengths = expected[n-1]
                paths = case["routes"]
                self.assertEqual(sorted(len(r["calls"]) for r in paths), lengths)
                self.assertEqual(Counter(r["relation"] for r in paths),
                                 Counter(entry=a, other=b, literal=c))
                seen = set()
                for route in paths:
                    calls = tuple(map(span, route["calls"]))
                    self.assertEqual(tuple(sorted(calls)), calls)
                    self.assertNotIn(calls, seen)
                    seen.add(calls)
                    origin = span(route["origin"])
                    self.assertEqual(origin == entry, route["relation"] == "entry")
                    if route["relation"] == "literal":
                        self.assertTrue(calls[1][0] < origin[0] < origin[1] < calls[1][1])
                if n == 5:
                    self.assertEqual(len({span(r["origin"]) for r in paths
                                          if r["relation"] == "literal"}), 1)
