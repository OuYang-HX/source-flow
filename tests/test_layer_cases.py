import re
import unittest
from collections import Counter
from itertools import product

from evaluation.quality.layer_cases import cases, registration


class LayerCasesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records = cases()

    def test_inventory(self):
        ids = [case["id"] for case in self.records]
        self.assertEqual(ids, sorted(set(ids)))
        self.assertEqual(len(ids), 330)
        families = {}
        for split in ("calibration", "heldout"):
            subset = [case for case in self.records if case["split"] == split]
            families[split] = {case["family"] for case in subset}
            for language in "java javascript typescript tsx arkts python go rust c cpp sql".split():
                items = [case for case in subset if case["language"] == language]
                self.assertEqual(Counter(case["expected"] for case in items),
                                 {"equal": 6, "different": 6, "unknown": 3})
                self.assertTrue(any(
                    case["expected"] == "different"
                    and Counter(case["before"]["rows"]) == Counter(case["after"]["rows"])
                    for case in items
                ))
        self.assertTrue(families["calibration"].isdisjoint(families["heldout"]))

    def test_edits_and_tables(self):
        for case in self.records:
            with self.subTest(case=case["id"]):
                frames, edits = [], []
                protected = case["group"] == "protection"
                for side in (case["before"], case["after"]):
                    source = side["source"].encode()
                    start, end = side["start"], side["end"]
                    frames.append((source[:start], source[end:]))
                    expr = source[start:end].decode()
                    edits.append(expr)
                    self.assertEqual(set(re.findall(r"\b[abc]\b", expr)), set("abc"))
                    self.assertTrue(expr.startswith("(") and expr.endswith(")"))
                    if protected:
                        self.assertIsNone(side["rows"])
                    else:
                        sql = case["language"] == "sql"
                        self.assertEqual(len(side["rows"]), 27 if sql else 8)
                        self.assertTrue(all(type(v) is bool or (sql and v is None)
                                            for v in side["rows"]))
                self.assertEqual(frames[0], frames[1])
                self.assertNotEqual(edits[0], edits[1])
                self.assertEqual(protected, any("probe(" in expr for expr in edits))
                same = case["before"]["rows"] == case["after"]["rows"]
                self.assertEqual(case["expected"],
                                 "unknown" if protected else "equal" if same else "different")

    def test_union_order(self):
        items = {r["language"]: r for r in self.records
                 if r["family"] == "union" and r["expected"] == "equal"}
        binary = [b or (c and a) for a, b, c in product([False, True], repeat=3)]
        # b, c, a in the old SQL text. min/max implement Kleene AND/OR.
        domain = [False, True, None]
        rank = {False: 0, None: 1, True: 2}
        ternary = [max(b, min(c, a, key=rank.get), key=rank.get)
                   for b, c, a in product(domain, repeat=3)]
        for language, item in items.items():
            for side in ("before", "after"):
                self.assertEqual(item[side]["rows"], ternary if language == "sql" else binary)

    def test_registration(self):
        stamp = registration()
        self.assertEqual(stamp, registration())
        self.assertEqual(stamp["count"], len(self.records))
        for key in ("inputs_sha256", "labels_sha256"):
            self.assertRegex(stamp[key], r"^[0-9a-f]{64}$")
