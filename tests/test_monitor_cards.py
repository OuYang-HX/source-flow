"""Independent scope and byte checks for the studio assignments."""

import re
import unittest
from collections import Counter
from itertools import product

from evaluation.quality.monitor_cards import cases


# Distinct receiver instances for the two independent method entries.
_LOCKS = {
    "plain-wash": (), "own-wash": ("first",), "class-wash": ("class",),
    "framed-wash": ("class",), "own-border": ("first",), "rack-border": ("first", "rack"),
    "double-border": ("first", "class"), "outer-border": ("class", "tray"),
    "own-mark": ("first",), "class-mark": ("class",), "plain-mark": (), "fixed-mark": (),
    "layered-stamp": ("first", "tray", "class"), "hand-stamp": ("first",),
    "after-stamp": (), "before-stamp": (),
    "separate-brushes": ("first",), "bare-brush": (), "class-brushes": ("class",),
    "rack-brushes": ("rack",), "separate-trays": ("rack",), "class-and-hand": ("first", "tray"),
    "inner-tray": ("first", "tray"), "outer-class": ("class", "rack"),
}
_PEERS = {
    "separate-brushes": ("second",), "bare-brush": ("class",), "class-brushes": ("class",),
    "rack-brushes": ("rack",), "separate-trays": ("tray",), "class-and-hand": ("class",),
    "inner-tray": ("class", "tray"), "outer-class": ("class",),
}


class MonitorCardsTest(unittest.TestCase):
    def test_inventory(self):
        rows = cases()
        self.assertEqual(len(rows), 36)
        for field in ("id", "family", "source"):
            self.assertEqual(len({r[field] for r in rows}), 36)
        for model, split in product(("shared", "monitor", "common"), ("calibration", "heldout")):
            part = [r for r in rows if (r["model"], r["split"]) == (model, split)]
            self.assertEqual(Counter(r["expected"] for r in part),
                             {"present": 2, "absent": 2, "unknown": 2})

    def test_spans(self):
        for row in cases():
            with self.subTest(card=row["id"]):
                self.assertEqual((row["file"], row["language"]), ("Scene.java", "java"))
                data = row["source"].encode("utf-8")
                matches = [m.span() for m in re.finditer(rb"(?:Scene\.)?ink = (?:x|[0-9])(?=;)", data)]
                self.assertIn((row["start"], row["end"]), matches)
                common = row["model"] == "common"
                for key in ("peerStart", "peerEnd"):
                    self.assertEqual(key in row, common)
                if row["group"] == "regular":
                    spans = [(row["start"], row["end"])]
                    if common:
                        spans.append((row["peerStart"], row["peerEnd"]))
                        self.assertIn(b"void ", data[row["end"]:row["peerStart"]])
                    self.assertEqual(matches, spans)
                elif common:
                    self.assertEqual((row["peerStart"], row["peerEnd"]), (None, None))

    def test_scope_labels(self):
        for row in cases():
            with self.subTest(card=row["id"]):
                family = row["family"]
                if family not in _LOCKS:
                    self.assertEqual((row["group"], row["expected"], row["depth"]),
                                     ("protection", "unknown", None))
                    continue
                locks = _LOCKS[family]
                self.assertEqual((row["group"], row["depth"]), ("regular", len(locks)))
                if row["model"] == "common":
                    match = set(locks).isdisjoint(_PEERS[family])
                elif row["model"] == "shared":
                    match = "class" not in locks
                else:
                    match = bool(locks)
                self.assertEqual(row["expected"], "present" if match else "absent")
