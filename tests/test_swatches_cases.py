import hashlib
import json
import unittest
from collections import Counter, defaultdict

from evaluation.quality import swatches_cases


class SwatchTests(unittest.TestCase):
    def test_inventory(self):
        rows = swatches_cases.cases()
        self.assertEqual(len(rows), 144)
        self.assertEqual([r["id"] for r in rows], sorted({r["id"] for r in rows}))
        families = defaultdict(list)
        languages = {"java", "python", "javascript", "typescript", "tsx", "arkts"}
        for row in rows:
            families[row["family"]].append(row)
        self.assertEqual(len(families), 24)
        for group in families.values():
            self.assertEqual(len(group), 6)
            self.assertEqual({r["language"] for r in group}, languages)
            self.assertEqual(len({r["split"] for r in group}), 1)
        for lang in languages:
            for split in ("calibration", "heldout"):
                counts = Counter((r["group"], r["expected"]) for r in rows
                                 if r["language"] == lang and r["split"] == split)
                self.assertEqual(counts, {("regular", "changed"): 5, ("regular", "equal"): 5,
                                          ("protection", "unknown"): 2})

    def test_rows_and_ranges(self):
        for row in swatches_cases.cases():
            self.assertEqual(row["model"], "text-delta")
            self.assertIn(row["inputs"], (1, 2, 3))
            versions = [row["before"], row["after"]]
            for v in versions:
                self.assertEqual(set(v), {"source", "start", "end"})
                data = v["source"].encode("utf-8")
                self.assertEqual(data[v["start"]:v["end"]], b"tone")
                self.assertEqual(v["start"], data.rindex(b"return tone") + len(b"return "))
            arities = [v["source"].split("paint(", 1)[1].split(")", 1)[0].count(",") + 1
                       for v in versions]
            self.assertEqual(arities[0], row["inputs"])
            old, new = row["oldValues"], row["newValues"]
            if row["group"] == "protection":
                self.assertEqual((old, new), (None, None))
                self.assertTrue(arities[0] != arities[1] or any("pickInk()" in v["source"] for v in versions))
                continue
            self.assertEqual(arities[0], arities[1])
            for table in (old, new):
                self.assertEqual(len(table), 1 << row["inputs"])
                self.assertTrue(any(x is not None for x in table))
                self.assertTrue(all(x is None or isinstance(x, str) for x in table))
            self.assertEqual(row["expected"], "equal" if old == new else "changed")

    def test_registration(self):
        full = swatches_cases.cases()
        keys = {"expected", "oldValues", "newValues"}
        labels = [{k: r[k] for k in keys | {"id"}} for r in full]
        inputs = [{k: r[k] for k in r.keys() - keys} for r in full]
        def digest(rows):
            s = json.dumps(rows, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
            return hashlib.sha256(s.encode("utf-8") + b"\n").hexdigest()
        self.assertEqual(swatches_cases.registration(),
                         dict(cases=digest(full), inputs=digest(inputs), labels=digest(labels)))
