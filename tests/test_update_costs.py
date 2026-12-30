"""Synthetic painting ledger replay only."""
import json
import tempfile
import unittest
from pathlib import Path

from evaluation.quality import syntax_comparison as panel
from evaluation.quality import update_costs


def write(file, rows):
    file.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


def fixtures():
    quality, pairs, trace = [], [], ["trace"]
    sha = "a" * 64
    for ext in panel.EXT:
        for prefix in ("", "retain-"):
            for key, _, files in panel.cases(ext):
                manifest = panel.digest({k: panel.fingerprint(v) for k, v in files.items()})
                quality.append([ext, prefix + key, sha if prefix else manifest, sha, sha])
    for cell in panel.cells():
        length = len(panel.lesson(*cell[:2]))
        trace.append([*cell, 1, int(not cell[2])])
        for r in range(panel.ROUNDS):
            times = [10, 20] if cell[0] == "java" else [20, 10]
            pairs.append([*cell, r, length, *times, 3, sha, sha, sha])
    return quality, pairs, trace


class Replay(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.quality, self.pairs, self.trace = fixtures()
        for name in update_costs.RUNS:
            mode = "baseline" if name == "baseline" else "candidate"
            write(self.folder / f"{name}.jsonl", [mode, *self.quality, *self.pairs])
            if mode == "candidate":
                write(self.folder / f"{name}.trace.jsonl", self.trace)

    def test_groups_and_differences(self):
        self.quality[0][3:] = ["b" * 64] * 2
        self.quality[len(self.quality) // (2 * len(panel.EXT))][2:] = ["b" * 64] * 3
        for row in self.pairs[:panel.ROUNDS]:
            row[7:] = [4] + ["c" * 64] * 3
        write(self.folder / "windows.jsonl", ["candidate", *self.quality, *self.pairs])
        result = update_costs.summarize(self.folder)
        self.assertEqual(result, json.loads(json.dumps(result, allow_nan=False)))
        self.assertEqual(len(result["differences"]), 6)
        for diff in result["differences"]:
            changed = int(diff["right"] == "windows")
            self.assertEqual(diff["quality"]["count"], 2 * changed)
            for field in ("queries", "incomplete"):
                self.assertEqual(diff[field]["count"], changed)
                if changed:
                    self.assertEqual(diff[field]["positions"][0]["position"], ["java", 512, False])
        groups = result["runs"]["windows"]["groups"]
        self.assertEqual(groups[0], dict(size=512, wide=False, min=.5, median=2,
                                         max=2, improved=10, incomplete=34, calls=11, reused=11))
        self.assertEqual(groups[1]["reused"], 0)
        self.assertIsNone(result["runs"]["baseline"]["groups"][0]["reused"])

    def test_bad_rows(self):
        rows = ["candidate", *self.quality, *self.pairs]
        for i, j, value in [(14, 2, "b" * 64), (1, 4, "b" * 64), (-1, 3, 0),
                            (-1, 4, 1), (-1, 5, True), (-1, 7, 4), (-1, 9, "d" * 64)]:
            with self.subTest(i=i, j=j):
                bad = rows.copy()
                bad[i] = rows[i].copy()
                bad[i][j] = value
                write(self.folder / "linux-a.jsonl", bad)
                with self.assertRaises(ValueError):
                    update_costs.summarize(self.folder)
        for bad in (rows[:-1], rows + [rows[-1]], ["baseline", *rows[1:]]):
            write(self.folder / "linux-a.jsonl", bad)
            with self.assertRaises(ValueError):
                update_costs.summarize(self.folder)

    def test_trace(self):
        for bad in (self.trace[:-1], self.trace + [self.trace[-1]],
                    ["trace", self.trace[2], *self.trace[2:]],
                    ["trace", ["java", 512, False, 1, 2], *self.trace[2:]]):
            write(self.folder / "linux-a.trace.jsonl", bad)
            with self.assertRaises(ValueError):
                update_costs.summarize(self.folder)
