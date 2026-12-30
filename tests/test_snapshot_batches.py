"""Validate benchmark packets without running Git or taking timings."""
import json
import unittest

from evaluation.quality import snapshot_batches as bench


def packet():
    readers = {"before": "1" * 64, "after": "2" * 64}
    pairs = []
    for i, mode in enumerate(["ns"] * 6 + ["bytes"] * 2):
        order = ["after", "before"] if i % 2 else ["before", "after"]
        sample = {"mode": mode, "order": order}
        for side, reader in readers.items():
            value = 100 if side == "before" else 75
            sample[side] = {"reader": reader, "cases": {
                case: [value, str(n) * 64] for n, case in enumerate(bench._CASES)
            }}
        pairs.append(sample)
    return {"readers": readers, "pairs": pairs}


class SnapshotBatchTests(unittest.TestCase):
    def test_sorted_json_preserves_order_and_paired_ratios(self):
        raw = packet()
        raw["pairs"][0]["after"]["cases"]["small"][0] = 500
        result = bench.summary(json.loads(json.dumps(raw, sort_keys=True)))
        self.assertEqual(result["small"]["ns"]["ratio"], 0.75)
        self.assertEqual(result["distinct"]["bytes"]["after"], 75)

    def test_drift_in_last_memory_pair_is_rejected(self):
        raw = packet()
        raw["pairs"][-1]["before"]["cases"]["shared"][1] = "f" * 64
        with self.assertRaises(ValueError):
            bench.summary(raw)

    def test_sample_protections(self):
        for change in (lambda rows: rows.pop(),
                       lambda rows: rows[1]["order"].reverse(),
                       lambda rows: rows[2]["after"].update(reader="0" * 64),
                       lambda rows: rows[3].update(mode="bytes"),
                       lambda rows: rows[4]["before"]["cases"].pop("single"),
                       lambda rows: rows[5]["after"]["cases"]["small"].__setitem__(0, True)):
            raw = packet()
            change(raw["pairs"])
            with self.assertRaises(ValueError):
                bench.summary(raw)

    def test_workload_bounds(self):
        unique = {}
        for case, (size, base, head) in bench._CASES.items():
            self.assertEqual(len(base), len(head))
            self.assertLessEqual(len(base), 8)
            self.assertLessEqual(size * 2 * len(base), 40 << 20)
            self.assertEqual(size % 64, 0)
            for label in base + head:
                self.assertEqual(unique.setdefault(label, size), size)
        self.assertLessEqual(sum(unique.values()), 40 << 20)
