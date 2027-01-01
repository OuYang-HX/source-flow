"""Exercise a tiny drawing history using a synthetic clock."""
from itertools import count
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from evaluation.quality import rolling


class RollingStudyTests(TestCase):
    def test_cumulative_edits(self):
        with patch.multiple(rolling, FILES=12, FUNCTIONS=2):
            sheets, rows = rolling._corpus(8)
            self.assertEqual(rolling._ticket(sheets, rows)["changed"], [8, 8, 8])
            self.assertEqual([group[0]["text"] for group in rows],
                             ["700", "7000", "70000", "700000"])
            self.assertEqual([group[-1]["text"] for group in rows], ["700"] * 4)

    def test_pair_replay(self):
        with TemporaryDirectory() as folder, patch.multiple(
                rolling, FILES=8, FUNCTIONS=2, CASES={"tiny": 4}, PAIRS=1,
                perf_counter_ns=count().__next__):
            output = Path(folder) / "trial"
            saved = rolling.session(output)
            case = saved["cases"]["tiny"]
            self.assertEqual(case["medianNs"]["cold"], 3)
            self.assertEqual(case["medianNs"]["rolling"], 7)
            self.assertEqual(case["medianNs"]["update"], [1, 1, 1])
            with self.assertRaises(FileExistsError):
                rolling.session(output)
            with patch("jstring.review.review", side_effect=AssertionError):
                self.assertEqual(saved, rolling.summary(output))
            path = output / "pairs.json"
            original = path.read_text(encoding="utf-8")
            for mistake in ("missing update", "wrong report", "wrong corpus"):
                data = json.loads(original)
                arm = data["pairs"][0]["rolling"]
                if mistake == "missing update":
                    arm["update"].pop()
                elif mistake == "wrong report":
                    arm["reports"][2] = arm["reports"][0]
                else:
                    data["tickets"]["tiny"]["bytes"][0] += 1
                path.write_text(json.dumps(data), encoding="utf-8")
                with self.assertRaises(ValueError):
                    rolling.summary(output)
