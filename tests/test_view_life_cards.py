"""Check only the frozen view drawings and their hand labels."""

from collections import Counter
from unittest import TestCase

from evaluation.quality.split_handle_cases import _If
from evaluation.quality.view_life_cards import cards


class ViewLifeCards(TestCase):
    def test_distribution(self):
        groups = cards()
        checks = ("owner-ended", "expired-view", "release-view")
        self.assertEqual(set(groups), {(c, s) for c in checks for s in ("calibration", "heldout")})
        families = set()
        for group in groups.values():
            self.assertIsInstance(group, tuple)
            self.assertEqual(Counter(card.expected for card in group),
                             {"present": 2, "absent": 2, "unknown": 2})
            for card in group:
                self.assertTrue(card.family.startswith("lens-"))
                families.add(card.family)
                if card.expected == "unknown":
                    self.assertEqual(card.states, ())
                else:
                    self.assertEqual(len(card.states), 4)
                    self.assertTrue(all(type(v) is bool for v in card.states))
                    self.assertEqual(any(card.states), card.expected == "present")
        self.assertEqual(len(families), 36)

    def test_shape(self):
        for (check, _), group in cards().items():
            for card in group:
                with self.subTest(name=card.family):
                    self.assertTrue(any(isinstance(s, _If) for s in card.steps))
                    self.assertIn("crop(", str(card.steps))
                    if check == "expired-view":
                        self.assertNotIn("retire(", str(card))
                    if check == "release-view":
                        self.assertNotIn("refresh(", str(card))
                    if card.helper:
                        _, param, body = card.helper
                        self.assertIn(body, [(f"retire({param})",), (f"refresh({param})",)])
                    names = set()
                    self.check_steps(card.steps, names, False)
                    self.assertIn("x", names)

    def check_steps(self, steps, names, branch):
        for step in steps:
            if isinstance(step, _If):
                self.assertRegex(step.test, r"^(flag|side) (==|!=) 0$")
                self.check_steps(step.yes, names.copy(), True)
                self.check_steps(step.no, names.copy(), True)
                continue
            self.assertNotIn(step, ("color(x)", "retire(x)"))
            if "crop(" in step:
                self.assertRegex(step, r"^[a-z]+ = crop\([a-z]+\)$")
                self.assertIn(step.split("(")[1][:-1], names)
            if " = " in step:
                name = step.split(" = ")[0]
                if branch:
                    self.assertIn(name, names)
                names.add(name)
