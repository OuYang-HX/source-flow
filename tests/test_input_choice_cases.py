import unittest
from collections import Counter

from evaluation.quality.input_choice_cases import cases


class InputChoiceCasesTest(unittest.TestCase):
    def test_corpus_and_partition(self):
        rows = cases()
        self.assertEqual(len(rows), 160)
        for field in ("id", "file", "source"):
            self.assertEqual(len({row[field] for row in rows}), 160)
        languages = {"java", "javascript", "typescript", "tsx", "arkts",
                     "python", "go", "c", "cpp", "rust"}
        self.assertEqual({row["language"] for row in rows}, languages)
        for language in languages:
            subset = [r for r in rows if r["language"] == language]
            self.assertEqual(Counter(r["split"] for r in subset), {
                "calibration": 8, "heldout": 8,
            })
            for split in ("calibration", "heldout"):
                partition = [r for r in subset if r["split"] == split]
                self.assertEqual(Counter((r["group"], r["expected"]) for r in partition), {
                    ("regular", "defer"): 3, ("regular", "keep"): 3,
                    ("protection", "keep"): 2,
                })
            self.assertEqual(len({r["family"] for r in subset}), 16)
            if language == "arkts":
                self.assertTrue(all(r["file"].endswith(".ets") for r in subset))
        calibration = {r["family"] for r in rows if r["split"] == "calibration"}
        heldout = {r["family"] for r in rows if r["split"] == "heldout"}
        self.assertTrue(calibration.isdisjoint(heldout))

    def test_supplement_labels_and_order(self):
        rows = cases()
        extra = {
            "literal": ("calibration", "regular", "defer"),
            "open_parameter": ("calibration", "regular", "keep"),
            "open_caller": ("calibration", "regular", "keep"),
            "unknown_caller_input": ("calibration", "protection", "keep"),
            "fixed_helper": ("heldout", "regular", "defer"),
            "fixed_relay": ("heldout", "regular", "defer"),
            "open_relay": ("heldout", "regular", "keep"),
            "unknown_helper": ("heldout", "protection", "keep"),
        }
        self.assertTrue(set(extra).isdisjoint(r["family"] for r in rows[:80]))
        self.assertEqual(Counter(r["family"] for r in rows[80:]), dict.fromkeys(extra, 10))
        for r in rows[80:]:
            self.assertEqual((r["split"], r["group"], r["expected"]), extra[r["family"]])

    def test_full_argument_at_call(self):
        patterns = {
            "alias": rb"[a-z]+Level",
            "single_caller": rb"[a-z]+Value",
            "distinct_callers": rb"[a-z]+Value",
            "unknown_result": rb"[a-z]+Read\(\)",
            "fixed_sum": rb"\d+ \+ \d+",
            "open_sum": rb"[a-z]+Value \+ \d+",
            "branch": rb"[a-z]+Level",
            "dynamic_index": rb"[a-z]+Items\[[a-z]+Index\]",
            "literal": rb"\d+",
            "open_parameter": rb"[a-z]+Value",
            "open_caller": rb"[a-z]+Value",
            "unknown_caller_input": rb"[a-z]+Value",
            "fixed_helper": rb"[a-z]+Seed\(\)",
            "fixed_relay": rb"[a-z]+Value \* 2",
            "open_relay": rb"[a-z]+Value \* 2",
            "unknown_helper": rb"[a-z]+Seed\(\)",
        }
        for row in cases():
            with self.subTest(case=row["id"]):
                data = row["source"].encode("utf-8")
                start, end = row["start"], row["end"]
                self.assertNotIn(b"@", data)
                self.assertRegex(data[:start], rb"return [a-z]+Draw\($")
                self.assertRegex(data[start:end], b"^" + patterns[row["family"]] + b"$")
                self.assertEqual(data[end:end + 1], b")")
