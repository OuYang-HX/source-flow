"""Independent checks for the hand-labelled album pairs."""

from collections import Counter
from string import ascii_letters
from unittest import TestCase

from evaluation.quality.album_style_cards import MODELS, POLICIES, cases


def _accept(caption, test):
    # Tilde is a division only for the second reader.
    value = caption.replace("|", "")
    anchor = "relative"
    if test["style"] == "portable":
        value = value.replace("~", "/")
        if value.startswith("//"):
            anchor = "double-root"
        elif value[0] in ascii_letters and value[1:2] == ":":
            value = value[2:]
            anchor = "volume-root" if value.startswith("/") else "volume"
    if anchor == "relative" and value.startswith("/"):
        anchor = "root"

    # The deepest prefix deficit counts parents without a prior child.
    balance = 0
    for part in value.split("/"):
        if part in ("", "."):
            continue
        balance += -1 if part == ".." else 1
        if balance < -test["maxAscents"]:
            return False
    return anchor in test["anchors"]


class AlbumStyleCards(TestCase):
    def test_pairs(self):
        rows = cases()
        self.assertEqual(len(rows), 84)
        self.assertEqual(set(MODELS), set(POLICIES))
        seen = set()
        counts = Counter()
        for row in rows:
            pair = row["night"], row["day"]
            for title in pair:
                self.assertEqual(title.count("|"), 1)
                self.assertTrue(all(title.split("|")))
                self.assertFalse(set(title).intersection({"'", '"', "\\"}))
            key = tuple(title.replace("|", "") for title in pair)
            self.assertNotIn(key, seen)
            seen.add(key)
            self.assertEqual(row["actual"] is None, row["expected"] is None)
            different = None if row["actual"] is None else row["actual"] != row["expected"]
            counts[row["model"], row["split"], different] += 1
        self.assertEqual(counts, {
            (model, split, different): count for model in MODELS
            for split in ("calibration", "heldout")
            for different, count in ((True, 3), (False, 2), (None, 1))
        })

    def test_readings(self):
        for row in cases():
            policy = POLICIES[row["model"]]
            self.assertEqual(policy["relation"], "different")
            for side, style in (("actual", "slash"), ("expected", "portable")):
                rule = policy[side]
                self.assertEqual(rule["kind"], "rewrite")
                self.assertEqual(rule["steps"], [dict(op="replace", old="~", new="\\", scope="all")])
                test = rule["test"]
                self.assertEqual((test["kind"], test["style"], test["form"]), ("hierarchy", style, "any"))
                if row[side] is not None:
                    with self.subTest(row=row, side=side):
                        self.assertEqual(row[side], [_accept(row[key], test) for key in ("night", "day")])
