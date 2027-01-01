"""Check only the hand-written drawing recipes, before language rendering."""

from collections import Counter
from itertools import product
import unittest

from evaluation.quality.branch_studio_cards import cards


_MODELS = ("double-release", "uncleared-release", "wrong-family")
_ROWS = tuple(product((0, 1), repeat=2))


class BranchStudioCardsTest(unittest.TestCase):
    def test_inventory(self):
        sets = cards()
        self.assertEqual(set(sets), set(product(_MODELS, ("calibration", "heldout"))))
        seen = set()
        for drawings in sets.values():
            self.assertEqual(Counter(d.expected for d in drawings),
                             {"present": 2, "absent": 2, "unknown": 2})
            for drawing in drawings:
                self.assertTrue(drawing.family.startswith("s-"))
                self.assertNotIn(drawing.family, seen)
                seen.add(drawing.family)
                self.assertTrue(any(not isinstance(step, str) for step in drawing.steps))
                if drawing.expected == "unknown":
                    self.assertEqual(drawing.states, ())
                else:
                    self.assertEqual(len(drawing.states), 4)
                    self.assertTrue(all(type(bit) is bool for bit in drawing.states))
                    self.assertEqual(drawing.expected, "present" if any(drawing.states) else "absent")

    def test_stamp_ledger(self):
        for (model, _), drawings in cards().items():
            for drawing in drawings:
                with self.subTest(card=drawing.family):
                    rows = tuple(self.trace(model, drawing, *row) for row in _ROWS)
                    if drawing.expected == "unknown":
                        self.assertIn(None, rows)
                    else:
                        self.assertEqual(rows, drawing.states)

    def trace(self, model, drawing, flag, side):
        switches = {"flag": flag, "side": side}
        kinds, written, returned = {}, set(), set()
        unresolved = False

        def visit(steps, names, nested=False):
            nonlocal unresolved
            for step in steps:
                if not isinstance(step, str):
                    key, op, zero = step.test.split()
                    self.assertEqual(zero, "0")
                    self.assertIn(op, ("==", "!="))
                    take = (switches[key] == 0) == (op == "==")
                    visit(step.yes if take else step.no, names, True)
                    continue
                target, assign, value = step.partition(" = ")
                if assign:
                    if nested:
                        self.assertIn(target, names)
                    if value in names:
                        names[target] = names[value]
                    else:
                        kind, number = value[:-1].split("(")
                        self.assertIn(kind, ("issue", "mix"))
                        self.assertIn(int(number), range(120, 191))
                        stamp = len(kinds)
                        kinds[stamp] = kind
                        names[target] = stamp
                    continue
                action, arg = step[:-1].split("(")
                if arg not in names:
                    self.assertIn(" + ", arg)
                    unresolved = True
                    continue
                stamp = names[arg]
                if action == "color":
                    written.add(stamp)
                elif action == "wipe":
                    written.discard(stamp)
                elif action in ("retire", "drain"):
                    self.assertEqual(action, "drain" if kinds[stamp] == "mix" else "retire")
                    returned.add(stamp)
                elif drawing.helper and action == drawing.helper[0]:
                    _, formal, body = drawing.helper
                    visit(body, {formal: stamp})
                else:
                    unresolved = True

        names = {}
        visit(drawing.steps, names)
        selected = names["x"]
        if model != "double-release":
            self.assertNotIn(selected, returned)
        if unresolved:
            return None
        return {"double-release": selected in returned,
                "uncleared-release": selected in written,
                "wrong-family": kinds[selected] == "mix"}[model]
