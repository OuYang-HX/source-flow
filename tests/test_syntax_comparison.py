"""Synthetic fixtures only."""
import json
import unittest

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

spec = spec_from_file_location("syntax_comparison", Path(__file__).resolve().parents[1] / "evaluation/quality/syntax_comparison.py")
panel = module_from_spec(spec)
spec.loader.exec_module(panel)


class Lessons(unittest.TestCase):
    def test_samples(self):
        for ext, size, wide in panel.cells():
            data = panel.lesson(ext, size)
            self.assertTrue(size <= len(data) < size + 160)
            other = panel.edit(data, wide)
            self.assertEqual(len(data), len(other))
            self.assertEqual(sum(a != b for a, b in zip(data, other)), 4 if wide else 2)
            self.assertEqual(panel.probes(data), panel.probes(other))

    def test_offline_injection(self):
        lines = ['"baseline"']
        for ext in panel.EXT:
            for prefix in ("", "retain-"):
                for key, _, files in panel.cases(ext):
                    sha = panel.digest({k: panel.fingerprint(v) for k, v in files.items()})
                    lines.append(json.dumps([ext, prefix+key, sha, "a", "a"]))
        for cell in panel.cells():
            for r in range(panel.ROUNDS):
                lines.append(json.dumps([*cell, r, cell[1], 20, 10, 3, "a", "a", "a"]))
        self.assertEqual(panel.summarize(lines)["costs"][0]["ratio"], 2)
        for i in (1, 14, -1):
            corrupt = lines.copy()
            row = json.loads(lines[i])
            row[-1] = "b"
            corrupt[i] = json.dumps(row)
            with self.assertRaises(ValueError):
                panel.summarize(corrupt)
