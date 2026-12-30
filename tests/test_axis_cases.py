import json
from pathlib import Path
import unittest

from evaluation.quality.axis_cases import EXT, frozen, registration


class AxisTests(unittest.TestCase):
    def test_registration(self):
        root = Path(__file__).resolve().parents[1]
        path = root / "evaluation/quality/results/axis_cases/registration.json"
        self.assertEqual(json.loads(path.read_text()), registration())
        rows = frozen()
        self.assertEqual(len(rows), 280)
        self.assertEqual(len(set(row["id"] for row in rows)), len(rows))
        rows[0]["routes"][0]["links"].clear()
        self.assertTrue(frozen()[0]["routes"][0]["links"])

    def test_spans(self):
        rows = frozen()
        for lang in EXT:
            batch = [r for r in rows if r["language"] == lang]
            self.assertEqual(len(set(r["source"] for r in batch)), 28)
            hits = 0
            counts = []
            for row in batch:
                data = row["source"].encode()

                def cut(span):
                    a, b = span
                    self.assertTrue(0 <= a < b <= len(data))
                    return data[a:b]

                self.assertEqual(cut([row["start"], row["end"]]), b"z")
                self.assertTrue(cut(row["focus"]).isdigit())
                if row["group"] == "protection":
                    self.assertIsNone(row["routes"])
                    continue
                paths = row["routes"]
                counts.append(len(paths))
                hits += row["focus"] in [p["terminal"] for p in paths]
                self.assertEqual(len(set(tuple(p["terminal"]) for p in paths)), len(paths))
                for path in paths:
                    self.assertTrue(cut(path["terminal"]).isdigit())
                    self.assertTrue(1 <= len(path["links"]) <= 3)
                    last = row["start"]
                    for link in path["links"]:
                        self.assertEqual(cut(link["formal"]), cut(link["returned"]))
                        self.assertEqual(data[link["returned"][0]-7:link["returned"][0]], b"return ")
                        call = cut(link["call"])
                        self.assertLess(link["call"][1], last)
                        last = link["call"][0]
                        prefix, args = call[:-1].split(b"(")
                        parts = args.split(b", ")
                        i = link["index"]
                        self.assertEqual(parts[i], cut(link["argument"]))
                        self.assertEqual(last + len(prefix) + 1 + sum(len(p)+2 for p in parts[:i]),
                                         link["argument"][0])
                        head = data.index(prefix + b"(") + len(prefix) + 1
                        formals = data[head:data.index(b")", head)].split(b", ")
                        self.assertIn(cut(link["formal"]), formals[i].replace(b":", b" ").split())
            self.assertEqual(hits, 12)
            self.assertEqual(len(counts), 24)
            self.assertTrue(min(counts.count(1), counts.count(2)) >= 4)
