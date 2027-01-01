"""Static checks against a separate paper inventory. Never run the drawings."""

import re
import unittest
from collections import Counter
from itertools import product

from evaluation.quality.handle_cases import cases


# Number each issue occurrence in paint from 1, even for equal palette numbers.
# Inventory just before the marked call: local identities and retired identities.
_INVENTORY = {
    "released-use": {
        "copy-before": (dict(a=2, b=1), {1}),
        "copy-after": (dict(a=2, b=1), {2}),
        "second-brush": (dict(a=1, b=2, c=2), {2}),
        "first-brush": (dict(a=1, b=2, c=2), {1}),
        "rear-layer": (dict(x=1, y=2, z=1), {1}),
        "front-layer": (dict(x=1, y=2, z=1), {2}),
        "late-stroke": (dict(x=2, y=2, z=1), {1}),
        "new-stroke": (dict(x=1, y=2, z=2), {1}),
    },
    "lost-reference": {
        "plain-overwrite": (dict(a=2), set()),
        "saved-copy": (dict(a=2, b=1), set()),
        "finish-later": (dict(a=2, b=2), {2}),
        "finish-earlier": (dict(a=2, b=2), {1}),
        "last-copy": (dict(x=2, y=2), set()),
        "shared-copy": (dict(x=2, y=2, z=1), set()),
        "background-copy": (dict(x=3, y=2, z=2), {2}),
        "foreground-copy": (dict(x=3, y=2, z=2), {1}),
    },
}


class HandleCasesTest(unittest.TestCase):
    def test_distribution(self):
        rows = cases()
        languages = "java javascript typescript tsx arkts python go c cpp rust".split()
        splits = ("calibration", "heldout")
        self.assertEqual(len(rows), 240)
        for key in ("id", "source"):
            self.assertEqual(len({row[key] for row in rows}), 240)
        counts = Counter((r["language"], r["model"], r["split"], r["expected"]) for r in rows)
        self.assertEqual(counts, Counter({
            key: 2 for key in product(languages, _INVENTORY, splits, ("present", "absent", "unknown"))
        }))
        families = {}
        for row in rows:
            key = (row["model"], row["split"], row["expected"])
            self.assertEqual(families.setdefault(row["family"], key), key)
        self.assertEqual(len(families), 24)
        self.assertEqual(Counter(r["family"] for r in rows), {name: 10 for name in families})

    def test_selection_and_roles(self):
        for row in cases():
            with self.subTest(case=row["id"]):
                data = row["source"].encode("utf-8")
                start, end = row["start"], row["end"]
                self.assertEqual(start, data.rindex(b"color("))
                self.assertRegex(data[start:end], rb"^color\([a-z]+\)$")
                self.assertRegex(data[end:], rb"^;?[\s}]*$")
                self.assertLess(data.index(b"issue("), data.index(b"color("))
                self.assertLess(data.index(b"color("), data.index(b"retire("))
                self.assertLess(data.index(b"retire("), data.index(b"paint("))
                self.assertLess(data.index(b"paint("), start)

    def test_inventory(self):
        for row in cases():
            with self.subTest(case=row["id"]):
                source = row["source"]
                if re.search(r"\b(?:cache|dry)\(|\+\s*[0-9]+\b", source):
                    self.assertEqual((row["group"], row["expected"]), ("protection", "unknown"))
                    continue
                self.assertEqual(row["group"], "regular")
                bindings, closed = _INVENTORY[row["model"]][row["family"]]
                paint = source.split("paint(", 1)[1]
                selected = re.findall(r"color\(([a-z]+)\)", paint)[-1]
                self.assertEqual(set(re.findall(r"\b([a-z]+) :?= ", paint)), set(bindings))
                issued = set(range(1, 1 + len(re.findall(r"issue\([1-9]\)", paint))))
                self.assertTrue(closed | set(bindings.values()) <= issued)
                if row["model"] == "released-use":
                    present = bindings[selected] in closed
                else:
                    # No global storage or re-acquisition. A lost open identity
                    # cannot reappear or be retired after its last overwrite.
                    present = bool(issued - closed - set(bindings.values()))
                self.assertEqual(row["expected"], "present" if present else "absent")
