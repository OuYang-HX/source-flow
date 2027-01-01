"""Static checks on inert annotations only."""

import unittest
from collections import Counter
from itertools import product

from evaluation.quality.disposition_cases import cases

# Paper inventory at the marked call, independent of rendering.
# Prior retirements, family mismatch, pending writes, open count, historical peak.
_INVENTORY = {
    "double-release": {
        "same-copy": 1, "same-number": 0, "saved-old": 1, "fresh-ink": 0,
        "fold-back": 1, "fold-front": 0, "closed-base": 1, "open-base": 0,
    },
    "wrong-family": {
        "mix-retired": 1, "mix-drained": 0, "issue-drained": 1, "issue-retired": 0,
        "old-pigment": 1, "new-pigment": 0, "base-issued": 1, "base-mixed": 0,
    },
    "uncleared-release": {
        "wet-copy": 1, "dry-copy": 0, "other-cleaned": 1, "never-painted": 0,
        "repainted": 1, "other-painted": 0, "saved-write": 1, "saved-clear": 0,
    },
    "outstanding-end": {
        "second-open": 1, "both-closed": 0, "orphaned": 1, "saved-closed": 0,
        "returned-open": 1, "returned-closed": 0, "hidden-sheet": 1, "visible-sheet": 0,
    },
    "peak-cost": {
        "eleven": 11, "ten": 10, "lost-cost": 14, "reused-cost": 7,
        "heavy-front": 12, "light-front": 10, "late-peak": 11, "zero-layer": 9,
    },
}


class DispositionCasesTest(unittest.TestCase):
    def test_distribution(self):
        rows = cases()
        languages = "java javascript typescript tsx arkts python go c cpp rust".split()
        keys = product(languages, _INVENTORY, ("calibration", "heldout"),
                       ("present", "absent", "unknown"))
        self.assertEqual(Counter((r["language"], r["model"], r["split"], r["expected"])
                                 for r in rows), Counter({key: 2 for key in keys}))
        for key in ("id", "source"):
            self.assertEqual(len({r[key] for r in rows}), 600)
        self.assertEqual(len({(r["model"], r["family"]) for r in rows}), 60)

    def test_paper_inventory(self):
        for row in cases():
            with self.subTest(card=row["id"]):
                model = row["model"]
                if row["expected"] == "unknown":
                    self.assertEqual(row["group"], "protection")
                    self.assertRegex(row["source"], r"glaze\(| \+ [12][,)]")
                    continue
                self.assertEqual(row["group"], "regular")
                value = _INVENTORY[model][row["family"]]
                limit = 10 if model == "peak-cost" else 0
                self.assertEqual(row["expected"], "present" if value > limit else "absent")

    def test_selection_and_options(self):
        for row in cases():
            with self.subTest(card=row["id"]):
                model = row["model"]
                options = dict(model=model, acquire="issue", release="retire", use="color")
                names = {"retire"}
                if model == "wrong-family":
                    options.update(otherAcquire="mix", otherRelease="drain")
                    names.add("drain")
                if model == "uncleared-release":
                    options.update(clear="wipe")
                if model == "peak-cost":
                    options.update(maximum=10)
                if model in {"peak-cost", "outstanding-end"}:
                    names = {"color"}
                self.assertEqual(row["options"], options)
                data = row["source"].encode()
                call = data[row["start"]:row["end"]].decode()
                arg = data[row["argStart"]:row["argEnd"]].decode()
                self.assertRegex(arg, r"^[a-z]$")
                self.assertIn(call, {f"{name}({arg})" for name in names})
                self.assertEqual(row["argStart"], row["end"] - 2)
                self.assertEqual(row["argEnd"], row["end"] - 1)
                self.assertFalse(data[row["end"]:].strip(b";} \n\t"))
