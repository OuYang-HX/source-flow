from collections import Counter
import unittest

from evaluation.quality.charcoal_cases import cases, registration


class CharcoalCasesTest(unittest.TestCase):
    def test_inventory(self):
        rows = cases()
        ids = [row["id"] for row in rows]
        self.assertEqual(ids, sorted(set(ids)))
        self.assertEqual(len(set(row["source"] for row in rows)), 36)
        self.assertEqual(len(set(row["family"] for row in rows)), 6)
        for split in ("calibration", "heldout"):
            part = [row for row in rows if row["split"] == split]
            self.assertEqual(sorted(Counter(row["family"] for row in part).values()), [6]*3)
            self.assertEqual(Counter(row["expected"] for row in part),
                             {"parameter-component": 6, "literal-only": 6, "unknown": 6})

    def test_offsets(self):
        for row in cases():
            with self.subTest(case=row["id"]):
                data = row["source"].encode()
                self.assertNotIn(b"@", data)
                self.assertEqual(row["start"], data.index(b"mark(") + 5)
                self.assertEqual(row["end"], data.index(b");", row["start"]))
                if row["expected"] == "unknown":
                    self.assertIsNone(row["leaves"])
                    self.assertEqual(row["group"], "protection")
                    continue
                self.assertEqual(row["group"], "regular")
                spans = [tuple(span) for span in row["leaves"]]
                self.assertTrue(spans)
                self.assertEqual(spans, sorted(set(spans)))
                names = []
                for lo, hi in spans:
                    token = data[lo:hi]
                    if token.isdigit():
                        self.assertFalse(data[lo-1:lo].isdigit() or data[hi:hi+1].isdigit())
                    else:
                        self.assertIn(token, (b"x", b"y"))
                        self.assertEqual(lo, data.index(token))
                        names.append(token)
                self.assertEqual(bool(names), row["expected"] == "parameter-component")

    def test_distinct_equal_numbers_and_shared_origin(self):
        rows = {row["id"]: row for row in cases()}
        for key, tokens in [("calibration-grip-04", [b"3", b"3"]),
                            ("heldout-relay-02", [b"x"]),
                            ("heldout-shadow-02", [b"y", b"0"]),
                            ("heldout-revisit-03", [b"3", b"4"])]:
            row = rows["charcoal-" + key]
            self.assertEqual([row["source"].encode()[a:b] for a, b in row["leaves"]], tokens)

    def test_fresh_registration(self):
        before = registration()
        cases()[0]["leaves"].clear()
        self.assertEqual(before, registration())
        self.assertEqual(before["count"], 36)
        for name in ("inputs_sha256", "labels_sha256"):
            self.assertRegex(before[name], r"^[0-9a-f]{64}$")
