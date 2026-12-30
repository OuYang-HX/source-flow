import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from evaluation.quality import decision_costs as costs


class DecisionCosts(TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.folder = Path(work.name)
        self.rows = []
        for case in costs.CASES:
            n = case[1]
            for i, order in enumerate(("legacy typed", *costs.ORDERS)):
                base = dict(count=n, aligned=True, consistent=True, digest="ef"*32,
                            reasons={"indeterminate": n}, unresolved=n)
                self.rows.append(dict(case=case, order=order, equal=True,
                                      legacy=dict(base, ns=10), typed=dict(base, ns=20 if i else 999)))

    def read(self):
        (self.folder / "pairs.jsonl").write_text(
            "".join(json.dumps(row) + "\n" for row in self.rows))
        return costs.summarize(self.folder)

    def test_keeps_slowdowns_and_unknowns(self):
        result = self.read()
        self.assertEqual(len(result), 17)
        self.assertEqual(result["value/2048/8"]["unresolved"], 2048)
        self.assertEqual(result["syntax/1/1"]["ratio"], 2)

    def test_rejects_drift(self):
        row = self.rows[-1]
        for change in (dict(error="oops"), dict(ns=0), dict(count=0), dict(aligned=False),
                       dict(consistent=False), dict(digest="aa"*32), dict(unresolved=0),
                       dict(reasons={"unsupported": 32})):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.rows[-1] = dict(row, typed={**row["typed"], **change})
                self.read()
        for change in (dict(order="legacy typed"), dict(equal=False)):
            self.rows[-1] = dict(row, **change)
            with self.assertRaises(ValueError):
                self.read()
        self.rows.pop()
        with self.assertRaises(ValueError):
            self.read()

    def test_exception_is_retained(self):
        def broken():
            raise RuntimeError("example")
        item, rows = costs.measure(broken, False, "value", [])
        self.assertIsNone(rows)
        self.assertIn("RuntimeError", item["error"])
