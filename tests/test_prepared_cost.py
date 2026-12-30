"""Small checks, including offline audit with synthetic durations."""
import importlib.util
import unittest
from pathlib import Path
from unittest.mock import patch

from jstring.review import review

source = Path(__file__).resolve().parents[1] / "evaluation/quality/prepared_cost.py"
spec = importlib.util.spec_from_file_location("prepared_cost", source)
panel = importlib.util.module_from_spec(spec)
spec.loader.exec_module(panel)


class PreparedCostTests(unittest.TestCase):
    def test_inputs(self):
        for name, (_, changes, *_) in panel.CELLS.items():
            base, heads = panel.corpus(name)
            self.assertEqual((base, heads), panel.corpus(name))
            for head in heads:
                edited = [p for p in head if base[p] != head[p]]
                self.assertEqual(len(edited), changes)
                self.assertEqual({Path(p).suffix for p in edited}, {".py", ".js", ".java"})

    def test_complete_report(self):
        base, heads = panel.corpus("small")
        head = heads[0]
        report = review(base, head, facts="parameters")
        d = panel.check(report, base, head)
        report["items"].reverse()
        self.assertNotEqual(panel.check(report, base, head), d)
        report["items"][0]["after"]["facts"]["parameters"]["complete"] = False
        with self.assertRaises(ValueError):
            panel.check(report, base, head)

    @patch.object(panel, "ROUNDS", 2)
    def test_audit(self):
        frozen = {n: dict(reports=list("abcd")) for n in panel.CELLS}
        rows = []
        for i, name, order in panel.schedule():
            _, changes, warm, inc, _ = panel.CELLS[name]
            stats = dict(cacheHits=int(warm), incrementalFiles=changes if inc else 0)
            row = dict(round=i, cell=name, order=order, reference=panel.digest(frozen))
            for arm, cost, setup in (("A", 10, 0), ("B", 5, 12)):
                calls = [dict(ns=[cost, 1], stats=stats, digest=d) for d in "abcd"]
                row[arm] = dict(setup=[setup, 0], calls=calls)
            rows.append(row)
        result = panel.audit(rows, frozen)
        self.assertFalse(result["fallback"]["matching"])
        self.assertEqual(result["local"]["through1"]["B_ns"], 17)
        self.assertEqual(result["local"]["through3"]["B_ns"], 27)
        self.assertEqual(result["local"]["total"]["paired_A_over_B"], 40 / 32)
        self.assertEqual(result["local"]["steady"]["paired_A_over_B"], 2)
        for broken in (rows[:-1], rows[::-1], rows + rows[:1]):
            with self.assertRaises(ValueError):
                panel.audit(broken, frozen)
        rows[0]["B"]["calls"][0]["digest"] = "wrong"
        with self.assertRaises(ValueError):
            panel.audit(rows, frozen)


if __name__ == "__main__":
    unittest.main()
