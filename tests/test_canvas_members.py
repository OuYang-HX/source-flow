"""Independent checks on the C++ classroom declarations and method counts."""

import unittest
from collections import Counter
from itertools import product

from evaluation.quality.canvas_members import cases


_HOPS = {
    "read-ink": 1, "write-ink": 1, "hidden-ink": 0, "shadow-ink": 0,
    "relayed-read": 2, "layered-write": 3, "detached-read": 0, "layered-shadow": 0,
}


class CanvasMembersTest(unittest.TestCase):
    def test_inventory(self):
        rows = cases()
        self.assertEqual(len(rows), 36)
        for field in ("id", "source"):
            self.assertEqual(len({r[field] for r in rows}), 36)
        for model, split in product(("open", "variable", "publicUse"), ("calibration", "heldout")):
            part = [r for r in rows if (r["model"], r["split"]) == (model, split)]
            self.assertEqual(Counter(r["expected"] for r in part),
                             {"present": 2, "absent": 2, "unknown": 2})

    def test_bytes(self):
        for row in cases():
            with self.subTest(card=row["id"]):
                self.assertTrue(row["id"].startswith("cpproute-"))
                self.assertEqual((row["file"], row["language"]), ("Scene.cpp", "cpp"))
                data = row["source"].encode("utf-8")
                start, end = row["start"], row["end"]
                line = data[data.rindex(b"\n", 0, start) + 1:data.index(b"\n", start)]
                self.assertEqual(line.strip(), data[start:end])
                self.assertEqual(data.index(b";", start) + 1, end)
                self.assertRegex(data[start:end], rb"^(?:const |mutable |volatile )?int \w+(?: = \d+)?;$")

    def test_labels(self):
        for row in cases():
            with self.subTest(card=row["id"]):
                model = row["model"]
                self.assertEqual("hops" in row, model == "publicUse")
                if row["group"] == "protection":
                    self.assertEqual((row["access"], row["final"], row["nested"], row.get("hops")),
                                     (None, None, None, None))
                    self.assertEqual(row["expected"], "unknown")
                    continue
                self.assertEqual(row["group"], "regular")
                data = row["source"].encode()
                prefix = data[:row["start"]].decode()
                access = "public" if "struct Scene" in prefix else "private"
                for line in prefix.splitlines():
                    if line in ("public:", "private:", "protected:"):
                        access = line[:-1]
                const = data[row["start"]:row["end"]].startswith(b"const ")
                self.assertEqual((row["access"], row["final"], row["nested"]), (access, const, "top"))
                if model == "publicUse":
                    self.assertEqual(access, "private")
                    self.assertEqual(row["hops"], _HOPS[row["family"]])
                    match = row["hops"] > 0
                else:
                    match = access == "public" and (model == "open" or not const)
                self.assertEqual(row["expected"], "present" if match else "absent")
