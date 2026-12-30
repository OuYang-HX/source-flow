import json
from collections import Counter
from pathlib import Path
import unittest

from evaluation.quality import condition_cases as f


class Conditions(unittest.TestCase):
    def test_registration(self):
        path = Path(f.__file__).parent / "results/condition_cases/registration.json"
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), f.frozen())
        all_items = f.frozen() + f.fixtures()
        for key in ("id", "file", "source"):
            self.assertEqual(len({item[key] for item in all_items}), len(all_items))

    def test_pairs(self):
        for items, count in ((f.frozen(), 7), (f.fixtures(), 1)):
            for lang in ("java", "python"):
                groups = Counter(i["group"] for i in items if i["language"] == lang)
                self.assertEqual(groups, dict(fails=count, safe=count, unreachable=count))
            for java, py in zip(items[::2], items[1::2]):
                self.assertEqual(java["outcomes"], py["outcomes"])
                self.assertEqual(java["group"], py["group"])

    def test_vectors(self):
        modes = set()
        for item in f.frozen() + f.fixtures():
            rows = item["outcomes"]
            self.assertEqual([r["bits"] for r in rows], list(range(1 << item["arity"])))
            labels = {r["enabled"] for r in rows}
            group = "fails" if "fail" in labels else "safe" if "pass" in labels else "unreachable"
            self.assertEqual(group, item["group"], item["id"])
            for row in rows:
                on, off = row["enabled"], row["disabled"]
                modes.update([on, off])
                self.assertIn(off, ("return", "bypass", "skip"))
                if on != "prior":
                    self.assertEqual(off, "skip" if on in ("pass", "fail") else on)
            raw = item["source"].encode()
            start, end = item["start"], item["end"]
            statement = raw[start:end].decode()
            self.assertTrue(statement.startswith("assert "))
            self.assertNotIn("\n", statement)
            self.assertEqual(statement.endswith(";"), item["language"] == "java")
            self.assertEqual(raw[end:end+1], b"\n")
        self.assertEqual(modes, {"return", "bypass", "skip", "prior", "pass", "fail"})

    def test_parameter_order(self):
        rows = f.outcomes(3, (f.branch(f.a, (f.stop,)), f.prior(f.b), f.target(f.c)))
        self.assertEqual([r["enabled"] for r in rows],
                         ["prior", "return", "fail", "return", "prior", "return", "pass", "return"])
        self.assertEqual([r["disabled"] for r in rows], ["skip", "return"] * 4)
