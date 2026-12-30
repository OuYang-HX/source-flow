import unittest
from tempfile import TemporaryDirectory
from pathlib import Path

from evaluation.quality import decision_depth as depth


class DepthTests(unittest.TestCase):
    def test_truth_tables(self):
        rows = list(depth.register())
        self.assertEqual(len({row["id"] for row in rows}), 56)
        for row in rows:
            source = row["source"].encode()
            expr = source[row["start"]:row["end"]].decode()
            token = "not " if row["file"].endswith(".py") else "!"
            count = expr.count(token)
            self.assertEqual(expr, token * count + "visible")
            self.assertEqual(row["depth"], count)
            self.assertEqual(row["over_limit"], count >= 65)
            guard = "class Drawing" in row["source"] and "static " not in row["source"]
            reason = "unsupported" if guard else "exhausted" if count >= 65 else "solved"
            self.assertEqual(row["expected"]["reason"], reason)
            facts = row["expected"]["facts"]
            if reason != "solved":
                self.assertIsNone(facts)
                continue
            outcomes = {"true": [], "false": [], "null": []}
            for initial in (False, True):
                value = initial
                for _ in range(count):
                    value = not value
                outcomes[str(value).lower()].append([initial])
            self.assertEqual(facts["counts"], {k: len(v) for k, v in outcomes.items()})
            self.assertEqual(facts["witnesses"], {k: v[0] if v else None for k, v in outcomes.items()})
            self.assertEqual(facts["essential"], [0])
            self.assertEqual(facts["verdict"], "mixed")

    def test_synthetic_replay(self):
        with TemporaryDirectory() as folder:
            depth.generate(folder)
            rows = [{"id": r["id"], **r["expected"]} for r in depth.checked(folder)]
            path = Path(folder) / "observed.jsonl"
            path.write_text(depth.lines(rows), encoding="utf8")
            self.assertEqual(depth.score(folder)["passed"], 56)
            rows[0]["facts"]["witnesses"]["true"] = [1]
            rows[-1]["reason"] = "solved"
            path.write_text(depth.lines(rows), encoding="utf8")
            self.assertEqual(depth.score(folder)["passed"], 54)
            path.write_text(depth.lines(rows[:-1]), encoding="utf8")
            with self.assertRaises(ValueError):
                depth.score(folder)
