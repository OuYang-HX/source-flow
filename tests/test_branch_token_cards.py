"""Inventory and hand-label invariants for studio token drawings."""

from collections import Counter
from unittest import TestCase

from evaluation.quality.branch_token_cards import cards
from evaluation.quality.split_handle_cases import _If


class BranchTokenCards(TestCase):
    def test_inventory(self):
        groups = cards()
        models = ("released-use", "lost-reference", "outstanding-end", "peak-cost")
        self.assertEqual(set(groups), {(m, s) for m in models for s in ("calibration", "heldout")})
        families, bodies = set(), set()
        for group in groups.values():
            self.assertIsInstance(group, tuple)
            self.assertEqual(Counter(c.expected for c in group),
                             {"present": 2, "absent": 2, "unknown": 2})
            for card in group:
                self.assertTrue(card.family.startswith("t-"))
                families.add(card.family)
                bodies.add((card.steps, card.helper))
        self.assertEqual(len(families), 48)
        self.assertEqual(len(bodies), 48)

    def test_drawing_contract(self):
        for group in cards().values():
            for card in group:
                with self.subTest(card=card.family):
                    if card.expected == "unknown":
                        self.assertEqual(card.states, ())
                    else:
                        self.assertEqual(len(card.states), 4)
                        self.assertTrue(all(type(v) is bool for v in card.states))
                        self.assertEqual(any(card.states), card.expected == "present")
                    self.assertRegex(card.steps[0], r"^x = issue\([0-9]+\)$")
                    self.assertNotIn("color(x)", card.steps)
                    self.assertTrue(any(isinstance(s, _If) for s in card.steps))
                    self.check_steps(card.steps, set(), False)

    def check_steps(self, steps, names, in_branch):
        for step in steps:
            if isinstance(step, _If):
                self.assertRegex(step.test, r"^(flag|side) (==|!=) 0$")
                self.assertTrue(step.yes)
                self.check_steps(step.yes, names.copy(), True)
                self.check_steps(step.no, names.copy(), True)
            elif " = " in step:
                name = step.split(" = ")[0]
                if in_branch:
                    self.assertIn(name, names)
                names.add(name)
