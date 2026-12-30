import ctypes
import hashlib
import unittest

from evaluation.quality import stable_cases as suite


class StableCases(unittest.TestCase):
    def test_identity(self):
        self.assertEqual(hashlib.sha256(suite.REGISTRATION.read_bytes()).hexdigest(),
                         "bc5cba4c942074ccc9c854000c200f0d61f948a4e55e8067ad55570673416766")
        self.assertEqual(suite.frozen(), suite.fixtures())

    def test_arithmetic(self):
        for x in (-2147483648, -32768, -1, 0, 1, 32767, 2147483647):
            for y in (-2147483648, -1, 1, 100000003, 2147483647):
                for actual, raw in ((suite.add(x, y), x + y),
                                    (suite.sub(x, y), x - y),
                                    (suite.mul(x, y), x * y)):
                    self.assertEqual(actual, ctypes.c_int32(raw).value)

    def test_inventory(self):
        cases = suite.frozen()
        self.assertEqual(len(cases), 88)
        for key in ("id", "file"):
            self.assertEqual(len({c[key] for c in cases}), len(cases))
        self.assertEqual(sum(c["protection"] for c in cases), 28)
        self.assertEqual(sum(c["samples"] for c in cases), 3155968)
        self.assertEqual(sum(c["matched"] == 0 for c in cases), 5)
        for c in cases:
            self.assertTrue(0 <= c["start"] < c["end"] <= len(c["source"].encode()))
            n = c["distinct"]
            self.assertTrue(0 <= n <= c["matched"] <= c["samples"] <= 65536)
            e = c["expected"]
            if not n:
                self.assertEqual(e, dict(min=None, max=None, values=[]))
                self.assertEqual(c["matched"], 0)
                continue
            limit = 2**(31 if c["type"] == "int" else 63)
            self.assertTrue(-limit <= e["min"] <= e["max"] < limit)
            self.assertLessEqual(n, e["max"] - e["min"] + 1)
            if n <= 6:
                self.assertEqual(len(e["values"]), n)
                self.assertEqual(e["values"], sorted(set(e["values"])))
                self.assertEqual((e["min"], e["max"]), (e["values"][0], e["values"][-1]))
            else:
                self.assertIsNone(e["values"])

    def test_complementary_conditions(self):
        core = [c for c in suite.frozen() if not c["protection"]]
        for group in ("chain_root", "root_chain", "shift_root", "root_shift",
                      "siblings", "difference", "boundary"):
            rows = [c for c in core if c["group"] == group]
            for i, j in ((0, 1), (2, 5), (3, 4)):
                self.assertEqual(rows[i]["matched"] + rows[j]["matched"], rows[i]["samples"])
