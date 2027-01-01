from collections import Counter
import re
import unittest

from evaluation.quality.role_cases import cases


class TestRoleCases(unittest.TestCase):
    def test_inventory(self):
        rows = cases()
        self.assertEqual(rows, cases())
        self.assertEqual(len(rows), 120)
        for key in ("id", "file", "source"):
            self.assertEqual(len({row[key] for row in rows}), 120)
        for language in ("cpp", "javascript", "typescript", "tsx", "arkts", "python"):
            for split in ("calibration", "heldout"):
                subset = [row for row in rows if row["language"] == language
                          and row["split"] == split]
                self.assertEqual(Counter(row["expected"] for row in subset),
                                 dict(matched=3, permuted=3, duplicate=1, different=1, unknown=2))
        self.assertTrue({r["family"] for r in rows if r["split"] == "heldout"}.isdisjoint(
            {r["family"] for r in rows if r["split"] == "calibration"}))

    def test_labels_from_source(self):
        for row in cases():
            with self.subTest(case=row["id"]):
                source = row["source"].encode("utf-8")
                target, paint = source.split(b"\n\n")
                self.assertEqual(row["target"], [0, len(target)])
                self.assertEqual(row["formals"], [list(m.span()) for m in
                                                  re.finditer(rb"\b[uvw]\b", target)])
                header = paint.splitlines()[0]
                offset = len(target) + 2
                slots = {m.group(): [offset + m.start(), offset + m.end()]
                         for m in re.finditer(rb"\b[abcd]\b", header)}
                self.assertEqual(list(slots), [b"a", b"b", b"c", b"d"])
                self.assertEqual(len(row["required"]), len(row["formals"]))
                for span in row["required"]:
                    self.assertIn(span, slots.values())

                start = source.rindex(b"draw(")
                end = source.index(b")", start) + 1
                self.assertEqual((row["start"], row["end"]), (start, end))
                args = source[start + 5:end - 1].split(b", ")
                self.assertEqual(len(args), len(row["formals"]))
                if any(re.search(rb"[-+*]", arg) for arg in args):
                    self.assertEqual(row["group"], "protection")
                    self.assertEqual(row["expected"], "unknown")
                    self.assertEqual(row["origins"], [])
                    continue

                self.assertEqual(row["group"], "regular")
                for name, value in re.findall(rb"([xyz])(?:: number)? = ([abcd])", paint):
                    slots[name] = slots[value]
                actual = [slots[arg] for arg in args]
                self.assertEqual(row["origins"], actual)
                required = row["required"]
                if actual == required:
                    verdict = "matched"
                elif sorted(actual) == sorted(required):
                    verdict = "permuted"
                elif any(actual.count(x) > max(1, required.count(x)) for x in actual):
                    verdict = "duplicate"
                else:
                    verdict = "different"
                self.assertEqual(row["expected"], verdict)
