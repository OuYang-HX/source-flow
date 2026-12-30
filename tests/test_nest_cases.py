import json
from pathlib import Path
import unittest

from evaluation.quality import nest_cases as fixtures


class CanvasTests(unittest.TestCase):
    def test_registration(self):
        path = Path(fixtures.__file__).parent / "results/nest_cases/registration.json"
        expected = json.dumps(fixtures.registration(), sort_keys=True, indent=2) + "\n"
        self.assertEqual(path.read_bytes(), expected.encode())

    def test_contract(self):
        rows = fixtures.frozen()
        self.assertEqual(rows, fixtures.frozen())
        self.assertEqual(len({r["id"] for r in rows}), 290)
        languages = "java python javascript typescript tsx arkts go rust c cpp".split()
        self.assertEqual({r["language"] for r in rows}, set(languages))
        for lang in languages:
            sample = [r for r in rows if r["language"] == lang]
            self.assertEqual([r["group"] for r in sample],
                             ["regular"] * 24 + ["protection"] * 5)
            self.assertEqual(len({r["source"] for r in sample}), len(sample))
            over = 0
            for r in sample:
                buf = r["source"].encode()
                part = buf[r["start"]:r["end"]]
                self.assertTrue(part.startswith(b"for "))
                if lang == "python":
                    self.assertEqual(buf[r["end"]:], b"\n")
                else:
                    self.assertTrue(part.endswith(b"}"))
                self.assertEqual(buf.count(part), 1)
                self.assertNotIn(b"\r", buf)
                self.assertTrue(buf.endswith(b"\n"))
                self.assertGreaterEqual(r["maximum"], 0)
                if r["group"] == "protection":
                    self.assertIsNone(r["counts"])
                    continue
                self.assertIn(r["nMax"], range(1, 7))
                self.assertEqual(len(r["counts"]), r["nMax"] + 1)
                over += max(r["counts"]) > r["maximum"]
            self.assertTrue(6 <= over <= 18)

    def test_explicit_tuples(self):
        # Independent breadth-first enumeration over design data only.
        for row, (_, _, plan) in zip(fixtures.frozen()[:24], fixtures._PLAN, strict=True):
            tokens = plan.split()
            self.assertIn(len(tokens), range(1, 6))
            for n, expected in enumerate(row["counts"]):
                points = [()]
                for token in tokens:
                    key = token.lower().rstrip("+")
                    children = []
                    for point in points:
                        if key == "n":
                            last = n
                        elif key.isdecimal():
                            last = int(key)
                        else:
                            last = point[ord(key) - ord("a")]
                        if token == key:
                            last -= 1
                        children.extend(point + (i,) for i in range(last + 1))
                    points = children
                self.assertEqual(len(points), expected)


if __name__ == "__main__":
    unittest.main()
