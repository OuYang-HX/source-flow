"""Check handwritten drawing labels with independent string operations."""

from itertools import product
from unittest import TestCase

from evaluation.quality.trim_cards import cards


_MODELS = ("space", "missing", "extra", "pair", "swap")
_ORDER = [(False, True), (True, False), (True, True), (False, False), (None, None), (None, None)]


def _check(model, text):
    if model == "space":
        return " " in text.strip(" ")
    if model == "missing":
        return "::" not in text
    if model == "extra":
        return text.count("::") >= 2
    if model == "pair":
        return (text[:1], text[-1:]) in {("▲", "●"), ("●", "▲")}
    if model == "swap":
        i = 0
        while i + 1 < len(text):
            if text[i:i + 2] in ("%1", "%2"):
                return True
            i += 2 if text[i:i + 2] == "%%" else 1
        return False
    raise AssertionError(model)


class TrimCardsTest(TestCase):
    def test_inventory(self):
        rows = list(cards())
        self.assertEqual(len(rows), 60)
        self.assertEqual(len({(r["night"], r["day"]) for r in rows}), 60)
        for model, split in product(_MODELS, ("calibration", "heldout")):
            part = [r for r in rows if (r["model"], r["split"]) == (model, split)]
            self.assertEqual([(r["left"], r["right"]) for r in part], _ORDER, (model, split))

    def test_labels(self):
        for row in cards():
            self.assertEqual(set(row), {"model", "split", "night", "day", "left", "right"})
            for path, label in (("night", "left"), ("day", "right")):
                text = row[path]
                with self.subTest(model=row["model"], text=text):
                    self.assertEqual(text.count("|"), 1)
                    self.assertRegex(text, r"^[一-鿿 ▲●:12%|]+$")
                    if row[label] is not None:
                        self.assertIs(_check(row["model"], text.replace("|", "")), row[label])
