"""Check the classroom cards alone, without rendering or parsing programs."""

from collections import Counter
from itertools import product
import unittest

from evaluation.quality.view_owner_cards import cards


_CHECKS = ("release-borrowed", "release-invalid", "release-marked")


class ViewOwnerCardsTest(unittest.TestCase):
    def test_inventory(self):
        groups = cards()
        self.assertEqual(set(groups), set(product(_CHECKS, ("calibration", "heldout"))))
        seen = set()
        for group in groups.values():
            self.assertEqual(Counter(d.expected for d in group), {"present": 2, "absent": 2, "unknown": 2})
            for d in group:
                self.assertTrue(d.family.startswith("mat-"))
                self.assertNotIn(d.family, seen)
                seen.add(d.family)
                self.assertTrue(any(not isinstance(step, str) for step in d.steps))
                if d.helper:
                    _, param, body = d.helper
                    for step in body:
                        self.assertIn(step, {f"{action}({param})" for action in ("color", "wipe", "retire")})

    def test_labels_and_reachable_guards(self):
        for (check, _), group in cards().items():
            for drawing in group:
                with self.subTest(card=drawing.family):
                    observed = tuple(self.trace(check, drawing, *bits) for bits in product((0, 1), repeat=2))
                    if drawing.expected == "unknown":
                        self.assertEqual(drawing.states, ())
                        self.assertIn(None, observed)
                    else:
                        self.assertTrue(all(type(bit) is bool for bit in drawing.states))
                        self.assertEqual(observed, drawing.states)
                        self.assertEqual(drawing.expected, "present" if any(observed) else "absent")

    def trace(self, check, drawing, flag, side):
        switches = {"flag": flag, "side": side}
        borrowed, marked, returned = set(), set(), set()
        unknown = False

        def visit(steps, env, nested=False):
            nonlocal unknown
            for step in steps:
                if not isinstance(step, str):
                    key, op, zero = step.test.split()
                    self.assertEqual(zero, "0")
                    self.assertIn(op, ("==", "!="))
                    take = (switches[key] == 0) == (op == "==")
                    visit(step.yes if take else step.no, env, True)
                    continue
                target, assign, expression = step.partition(" = ")
                if assign:
                    if nested:
                        self.assertIn(target, env)
                    if expression in env:
                        self.assertNotIn(env[expression][0], returned)
                        env[target] = env[expression]
                        continue
                    action, arg = expression[:-1].split("(")
                    if action == "crop":
                        self.assertFalse(nested)
                        parent = env[arg][0]
                        self.assertNotIn(parent, returned)
                        env[target] = parent, True
                    else:
                        self.assertIn(action, ("issue", "loan"))
                        self.assertIn(int(arg), range(120, 211))
                        canvas = object()
                        if action == "loan":
                            self.assertNotEqual(check, "release-marked")
                            borrowed.add(canvas)
                        env[target] = canvas, False
                    continue
                action, arg = step[:-1].split("(")
                if arg not in env:
                    self.assertIn(" + ", arg)
                    unknown = True
                    continue
                canvas, view = env[arg]
                self.assertNotIn(canvas, returned)
                if action == "color":
                    marked.add(canvas)
                elif action == "wipe":
                    self.assertFalse(view)
                    marked.discard(canvas)
                elif action == "retire":
                    self.assertFalse(view)
                    self.assertNotIn(canvas, borrowed)
                    returned.add(canvas)
                elif drawing.helper and action == drawing.helper[0]:
                    _, formal, body = drawing.helper
                    visit(body, {formal: env[arg]})
                else:
                    unknown = True

        env = {}
        visit(drawing.steps, env)
        canvas, view = env["x"]
        if check != "release-invalid":
            self.assertFalse(view)
            self.assertNotIn(canvas, returned)
        if unknown:
            return None
        if check == "release-invalid":
            return view or canvas in borrowed or canvas in returned
        if check == "release-borrowed":
            return canvas in borrowed
        return canvas in marked
