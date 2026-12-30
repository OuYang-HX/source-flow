"""Synthetic clocks only. No engine or source execution."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from evaluation.quality import visit_rotations as rotations


class RotationTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(dir=".")
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve()
        self.out = root / "raw"
        self.roots = [root / name for name in ("old", "new")]
        for snapshot in self.roots:
            helper = snapshot / "evaluation/quality/branch_cost.py"
            helper.parent.mkdir(parents=True)
            helper.write_bytes(Path(rotations.visit.branch_cost.__file__).read_bytes())
        self.jobs = [dict(id=f"item{i}", file="exercise.txt", source="neutral",
                          start=0, end=1) for i in range(1, 30)]
        self.expected = {j["id"]: dict(result="sample", number=i)
                         for i, j in enumerate(self.jobs, 1)}
        self.engines = ["a" * 64, "b" * 64]
        self.calls = []

    def trial(self, root, payload):
        arm = self.roots.index(root)
        jobs = json.loads(payload)
        self.calls.append((arm, jobs))
        answers = [[j["id"], self.expected[j["id"]]] for j in jobs]
        times = [d["number"] * (arm + 1) for _, d in answers]
        return dict(engineSha256=self.engines[arm], answersSha256=rotations._digest(answers),
                    cold=times, repeat=[3 * t for t in times])

    def measure(self):
        with patch.object(rotations.visit, "_run", self.trial):
            rotations.measure(self.out, self.jobs, *self.roots)

    def summary(self):
        return rotations.summarize(self.out, self.jobs, self.expected, *self.engines,
                                   {"subset": ["item2", "item5"]})

    def test_order_and_alignment(self):
        self.measure()
        raw = self.out.read_text()
        for private in ("item", "exercise.txt", "neutral", "sample", str(self.out.parent)):
            self.assertNotIn(private, raw)
        self.assertEqual(len(self.calls), 48)
        for index, call in enumerate(self.calls):
            pair, within = divmod(index, 2)
            offset = pair * 29 // 24
            self.assertEqual(call, (pair % 2 ^ within, self.jobs[offset:] + self.jobs[:offset]))
        result = self.summary()
        self.assertEqual(result["jobsSha256"], rotations._digest(self.jobs))
        subset = result["groups"]["subset"]
        self.assertEqual(subset["cold"]["oldNs"], [7] * 24)
        self.assertEqual(subset["repeat"]["newNs"], [42] * 24)
        self.assertEqual(subset["cold"]["medianNewOverOld"], 2)
        self.jobs.reverse()
        with self.assertRaises(ValueError):
            self.summary()

    def test_resealed_changes(self):
        self.jobs = self.jobs[:5]
        self.expected = {j["id"]: self.expected[j["id"]] for j in self.jobs}
        self.measure()
        self.summary()
        raw = self.out.read_bytes()
        for field, value in (("offset", True), ("offset", 0), ("arm", "old"), ("pair", 6),
                             ("answersSha256", "c" * 64), ("engineSha256", self.engines[0]),
                             ("repeat", [0] * 5), ("cold", [True] * 5)):
            with self.subTest(field=field, value=value):
                data = json.loads(raw)
                del data["checksum"]
                data["rows"][10][field] = value
                data["checksum"] = rotations._digest(data)
                self.out.write_bytes(rotations._compact(data))
                with self.assertRaises(ValueError):
                    self.summary()
