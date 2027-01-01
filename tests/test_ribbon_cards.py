"""Check the drawings directly, without evaluating generated source."""

from itertools import groupby, product
import unittest

from evaluation.quality.ribbon_cards import cards


def _painted(model, text):
    if model == "stop":
        return "!" in text[:-1]
    if model == "note":
        return "~:" in text
    if model == "stamp":
        return ":R:" in text
    if model == "slot":
        return any(f"@{letters}@" in text for letters in ("a", "b", "aa", "ab", "ba", "bb"))
    if model == "wild":
        return any(len(list(run)) % 2 == 1 for symbol, run in groupby(text) if symbol == "*")
    raise ValueError(model)


class RibbonCardsTests(unittest.TestCase):
    def test_inventory(self):
        rows = list(cards())
        self.assertEqual(len(rows), 60)
        self.assertEqual(len({(r["night"], r["day"]) for r in rows}), 60)
        for model, split in product(("stop", "note", "stamp", "slot", "wild"),
                                    ("calibration", "heldout")):
            group = [r for r in rows if (r["model"], r["split"]) == (model, split)]
            self.assertEqual([(r["left"], r["right"]) for r in group],
                             [(False, True), (True, False), (True, True), (False, False),
                              (None, None), (None, None)])

    def test_ribbons(self):
        seen = set()
        for row in cards():
            with self.subTest(card=row):
                self.assertEqual(set(row), {"model", "split", "night", "day", "left", "right"})
                pair = []
                for drawing, answer in (("night", "left"), ("day", "right")):
                    ribbon = row[drawing]
                    self.assertRegex(ribbon, r"\A[一-鿿◆◇△○ !~:R@ab*]+\|[一-鿿◆◇△○ !~:R@ab*]+\Z")
                    text = ribbon.replace("|", "")
                    pair.append(text)
                    if row[answer] is not None:
                        self.assertIs(row[answer], _painted(row["model"], text))
                self.assertNotIn(tuple(pair), seen)
                seen.add(tuple(pair))
