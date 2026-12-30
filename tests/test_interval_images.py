"""Reference checks and mocked scoring. No solver import or bulk replay."""
from io import BytesIO
from itertools import product
import json
import unittest

from evaluation.quality import interval_images as oracle


class IntervalReferenceTest(unittest.TestCase):
    def test_division_rounds_towards_zero(self):
        for bits in (32, 64):
            low = -(2 ** (bits - 1))
            for a, b, q, r in ((-11, 4, -2, -3), (11, -4, -2, 3), (-11, -4, 2, -3),
                               (0, -2, 0, 0), (-1, 8, 0, -1), (low, -1, low, 0),
                               (low + 1, -1, -low - 1, 0), (low, low, 1, 0)):
                self.assertEqual(oracle._point("/", a, b, bits), q)
                self.assertEqual(oracle._point("%", a, b, bits), r)
            self.assertIsNone(oracle._point("/", low, 0, bits))
            self.assertIsNone(oracle._point("%", 0, 0, bits))

    def test_masked_distances_and_signed_order(self):
        for bits in (32, 64):
            low = -(2 ** (bits - 1))
            for distance in (-bits, 0, bits, 2 * bits):
                for op in ("<<", ">>", ">>>"):
                    self.assertEqual(oracle._point(op, low + 2, distance, bits), low + 2)
            self.assertEqual(oracle._point("<<", 1, -1, bits), low)
            self.assertEqual(oracle._point("<<", low, 1, bits), 0)
            self.assertEqual(oracle._point(">>", -3, 1, bits), -2)
            self.assertEqual(oracle._point(">>>", -1, -1, bits), 1)
            self.assertEqual(oracle._point(">>>", -1, 1, bits), -low - 1)
        self.assertEqual(oracle._point("<<", 1, 32, 32), 1)
        self.assertEqual(oracle._point("<<", 1, 32, 64), 4294967296)

    def test_bit_digit_truth_tables(self):
        # Tiny scalar check only. The optional all-interval toy matrix is offline.
        for a, b in product(range(-8, 8), repeat=2):
            self.assertEqual(oracle._point("&", a, b, 4), a & b)
            self.assertEqual(oracle._point("|", a, b, 4), a | b)
            self.assertEqual(oracle._point("^", a, b, 4), a ^ b)
        with self.assertRaises(ValueError):
            oracle._point(">>", 1, 1, 4)

    def test_endpoint_proofs_and_registered_scale(self):
        short = sum(1 for bits in (32, 64) for op in oracle._BASE + oracle._SHIFTS
                    for _ in oracle._short(bits, op))
        self.assertEqual(short, 3310)
        for bits in (32, 64):
            rows = [oracle._row("proof", bits, op, a, b, proof)
                    for op, a, b, *proof in oracle._proofs(bits)]
            self.assertEqual(len(rows), 33)
            self.assertEqual(sum(r["label"]["normal"] == 0 for r in rows), 2)
            for row in rows:
                for x, y, result in row["label"]["witnesses"]:
                    self.assertEqual(oracle._point(row["query"]["op"], x, y, bits), result)
        self.assertEqual((16 * 17 // 2) ** 2 * 5, 92480)

    def test_interior_extremum_and_holes(self):
        row = oracle._row("short", 32, "%", (4, 8), (4, 4))
        self.assertEqual(row["label"]["witnesses"], [(4, 4, 0), (7, 4, 3)])
        shift = oracle._row("short", 32, "<<", (1, 3), (2, 2))
        self.assertEqual(shift["label"]["distinct"], 3)
        self.assertEqual(shift["label"]["bounds"], (4, 12))
        self.assertEqual(oracle._classify(shift["label"], (4, 12), 32)["outcome"], "tight")

    def test_zero_divisor_and_mixed_normal_domain(self):
        def refuse(*args):
            raise ValueError("unsupported")

        zero = oracle._row("short", 64, "/", (-2, 2), (0, 0))
        self.assertEqual(oracle._grade(refuse, zero)[0]["outcome"], "refusedEmpty")
        self.assertEqual(oracle._grade(lambda *args: (0, 0), zero)[0]["outcome"], "answeredEmpty")
        mixed = oracle._row("short", 64, "/", (-2, 2), (-1, 1))
        self.assertEqual(mixed["label"]["exceptional"], 5)
        self.assertEqual(mixed["label"]["normal"], 10)
        self.assertEqual(oracle._grade(refuse, mixed)[0]["outcome"], "unknown")
        self.assertEqual(oracle._grade(lambda *args: (-2, 2), mixed)[0]["outcome"], "tight")

    def test_missed_values_and_width(self):
        row = oracle._row("short", 32, "%", (4, 8), (4, 4))
        result, _ = oracle._grade(lambda *args: (-1, 1), row)
        self.assertEqual(result["outcome"], "omitted")
        self.assertEqual(result["missed"], [(7, 4, 3)])
        result, _ = oracle._grade(lambda *args: (-2, 8), row)
        self.assertEqual((result["outcome"], result["extra"]), ("loose", (2, 5)))
        for bad in ((True, 1), (9, 2), (0, 2147483648), (1,), None):
            self.assertEqual(oracle._classify(row["label"], bad, 32)["outcome"], "malformed")

    def test_partial_information_never_scores_tightness(self):
        row = oracle._row("probe", 64, "|", (-100000, -1), (0, 100000))
        known = row["label"]["bounds"]
        self.assertEqual(oracle._classify(row["label"], known, 64)["outcome"], "noCounterexample")
        self.assertEqual(oracle._classify(row["label"], (0, 0), 64)["outcome"], "omitted")

    def test_budget_and_exceptions(self):
        def query(op, a, b, c, d, bits, budget):
            budget.spend()
            budget.spend(2)
            return 0, 3

        def ignore(*args):
            try:
                args[-1].spend(2)
            except ValueError:
                return 0, 3

        row = oracle._row("short", 32, "%", (4, 8), (4, 4))
        full = oracle._grade(query, row, 3)[0]
        self.assertEqual((full["outcome"], full["calls"], full["spent"]), ("tight", 2, 3))
        denied = oracle._grade(query, row, 2)[0]
        self.assertEqual((denied["outcome"], denied["spent"], denied["requested"]), ("budget", 1, 3))
        self.assertEqual(oracle._grade(ignore, row, 1)[0]["outcome"], "ignoredBudget")
        self.assertEqual(oracle._grade(lambda *a: a[-1].spend(-1), row)[0]["outcome"], "invalidCharge")
        self.assertEqual(oracle._grade(lambda *args: ()[0], row)[0]["outcome"], "exception")

    def test_timing_is_separate(self):
        row = oracle._row("short", 32, "&", (0, 0), (-1, 1))
        snapshots = []
        for _ in range(2):
            output, times = BytesIO(), BytesIO()
            report, cpu = oracle._run(lambda *args: (0, 0), [(7, row)], output, times, (32,))
            snapshots.append((report, output.getvalue()))
            self.assertEqual(report["outcomes"], {"tight": 1})
            self.assertEqual(cpu["n"], 1)
            self.assertNotIn("ns", json.loads(output.getvalue()))
            self.assertGreaterEqual(json.loads(times.getvalue())["ns"], 0)
        self.assertEqual(snapshots[0], snapshots[1])


if __name__ == "__main__":
    unittest.main()
