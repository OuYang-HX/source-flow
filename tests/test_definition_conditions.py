from copy import deepcopy
from unittest import TestCase

from jstring.review_queue import select
from tests.test_argument_dependency import FACT, QUEUE, ask, fact, review_page

CONTROL = dict(conditions="definitions", outputMask=1)
PAGE = """def sketch(x, y, z):
    tone = y
    if x > 0:
        if z > 0:
            tone = 2
    draw(tone, z)
"""


class DefinitionConditions(TestCase):
    def test_transitive_parents_and_overwrite(self):
        answer = fact(PAGE, **CONTROL)
        self.assertEqual(answer["comparison"], "present", answer)
        self.assertEqual(answer["conditionDependencies"], [5])
        self.assertEqual(answer["valueDependencies"], [2])
        self.assertEqual(answer["dependencies"], [7])
        self.assertEqual(fact(PAGE, outputMask=1)["comparison"], "unknown")
        changed = PAGE.replace("    draw", "    tone = y\n    draw")
        self.assertEqual(fact(changed, **CONTROL)["dependencies"], [2])
        self.assertTrue(select(review_page(PAGE, **CONTROL), QUEUE)[0])
        self.assertFalse(select(review_page(changed, **CONTROL), QUEUE)[0])

    def test_condition_locals_and_arms(self):
        changed = PAGE.replace("    if x > 0:", "    enabled = x > 0\n    if enabled:")
        data = fact(changed, **CONTROL)
        self.assertEqual(data["conditionDependencies"], [5], data)
        for test in ("x", "x > 0", "not x", "x and z"):
            src = "def sketch(x, y, z):\n    draw(y if " + test + " else z)\n"
            data = fact(src, **CONTROL)
            self.assertEqual(data["conditionDependencies"], [5 if test == "x and z" else 1], data)
            self.assertEqual(data["valueDependencies"], [6])
        self.assertEqual(ask(PAGE, conditions=True)["reason"], "invalid_input")
        self.assertEqual(fact(PAGE.replace("x > 0", "check(x)"), **CONTROL)["comparison"], "unknown")

    def test_conditions_across_named_call_and_queue_proof(self):
        src = """def show(a, b):
    v = 2
    if b < 2:
        v = a
    draw(v)
def sketch(x, y, z):
    show(y, z)
"""
        data = fact(src, **CONTROL)
        self.assertEqual(data["comparison"], "absent", data)
        self.assertEqual((data["valueDependencies"], data["conditionDependencies"]), ([2], [4]))
        report = review_page(src, **CONTROL)
        self.assertFalse(select(report, QUEUE)[0])
        for change in (lambda f: f.update(conditionDependencies=[0]),
                       lambda f: f.update(valueDependencies=[0]),
                       lambda f: f.pop("conditions"),
                       lambda f: next(n for n in f["nodes"] if n["kind"] == "guarded-values").update(valueCount=3)):
            edited = deepcopy(report)
            change(edited["items"][0]["after"]["facts"][FACT])
            self.assertTrue(select(edited, QUEUE)[0])

    def test_branch_does_not_prove_actual_change(self):
        src = "def sketch(x, y):\n    draw(9 if x else 9)\n"
        data = fact(src, **CONTROL)
        self.assertEqual((data["comparison"], data["conditionDependencies"]), ("present", [1]))
