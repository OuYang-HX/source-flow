"""Use synthetic decisions and clock values only."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from evaluation.quality import visit_cost as cost


class VisitCostTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()  # TEMP can use a Windows 8.3 alias.
        self.out = root / "raw"
        self.base, self.head = root / "base", root / "head"
        for folder in (self.base, self.head):
            path = folder / "evaluation/quality/branch_cost.py"
            path.parent.mkdir(parents=True)
            path.write_bytes(Path(cost.branch_cost.__file__).read_bytes())
        self.jobs = [dict(id=k, file="board", source="private text", start=0, end=1)
                     for k in ("b", "a")]
        self.expected = {k: {"reason": "mock", "details": [k]} for k in ("b", "a")}
        self.old, self.new = "1" * 64, "2" * 64
        digest = cost._digest(list(self.expected.items()))
        order = []

        def run(folder, payload):
            self.assertEqual(json.loads(payload), self.jobs)
            i = len(order) // 2
            order.append(folder)
            old = folder == self.base
            return dict(cold=[1 + i, 2] if old else [4, 2],
                        repeat=[2, 2] if old else [3, 5], answersSha256=digest,
                        engineSha256=self.old if old else self.new)

        with patch.object(cost, "_run", run):
            cost.measure(self.out, self.jobs, self.base, self.head)
        self.assertEqual(order, [self.base, self.head, self.head, self.base] * 12)

    def report(self, groups):
        return cost.summarize(self.out, self.jobs, self.expected, self.old, self.new, groups)

    def test_groups(self):
        groups = self.report({"first": ["b"], "empty": []})["groups"]
        self.assertEqual(groups["all"]["cold"]["medianOldNs"], 14.5)
        self.assertEqual(groups["first"]["cold"]["newOverOld"], [4/i for i in range(1, 25)])
        self.assertEqual(groups["all"]["repeat"]["medianNewOverOld"], 2)
        self.assertEqual(groups["empty"]["repeat"]["newOverOld"], [])
        self.assertIsNone(groups["empty"]["cold"]["medianNewOverOld"])
        for value in ("private text", "details", str(self.base), "board"):
            self.assertNotIn(value, self.out.read_text())

    def test_denominators(self):
        for groups in ({"all": []}, {"x": ["a", "a"]}, {"x": ["c"]}):
            with self.assertRaises(ValueError):
                self.report(groups)
        self.expected["a"]["details"].append(1)
        with self.assertRaises(ValueError):
            self.report({})

    def test_evidence(self):
        raw = self.out.read_bytes()
        for mutate in (lambda rows: rows.pop(),
                       lambda rows: rows.reverse(),
                       lambda rows: rows[0].update(pair=False),
                       lambda rows: rows[0].update(engineSha256=self.new),
                       lambda rows: rows[-1].update(answersSha256="0"*64),
                       lambda rows: rows[1].update(repeat=[1]),
                       lambda rows: rows[2].update(cold=[True, 1]),
                       lambda rows: rows[3].update(cold=[0, 1])):
            data = json.loads(raw)
            mutate(data["rows"])
            del data["checksum"]
            data["checksum"] = cost._digest(data)
            self.out.write_bytes(cost._compact(data))
            with self.assertRaises(ValueError):
                self.report({})
        data = json.loads(raw)
        data["rows"][0]["cold"][0] += 1
        self.out.write_bytes(cost._compact(data))
        with self.assertRaises(ValueError):
            self.report({})
