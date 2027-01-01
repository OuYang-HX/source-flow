from copy import deepcopy
from unittest import TestCase

from jstring.review_queue import select
from tests.test_argument_dependency import FACT, QUEUE, fact, review_page
from tests.test_operand_cells import CELLS, returned
from tests.test_operand_fields import FIELDS

ASK = dict(CELLS, conditions="definitions")
DRAW = """def sketch(x, y, z):
    pad = [x, z]
    b = pad
    if y:
        b[0] = z
    else:
        pad[0] = 0
    draw(pad[0])
"""


class Joins(TestCase):
    def test_arms_are_kept_separate_from_their_selector(self):
        f = fact(DRAW, **ASK)
        self.assertEqual(f["dependencies"], [6], f)
        self.assertEqual((f["valueDependencies"], f["conditionDependencies"]), ([4], [2]))
        self.assertFalse(select(review_page(DRAW, **ASK), QUEUE)[0])
        self.assertEqual(fact(DRAW, **CELLS)["comparison"], "unknown")
        for key in (2, 4):
            self.assertEqual(fact(DRAW, inputMask=key, **ASK)["comparison"], "present")

    def test_keep_unwritten_side_and_drop_overwritten_guards(self):
        one = DRAW.replace("    else:\n        pad[0] = 0\n", "")
        self.assertEqual(fact(one, **ASK)["dependencies"], [7])
        early = DRAW.replace("b[0] = z", "b[0] = x\n        pad[0] = z")
        self.assertEqual(fact(early, **ASK)["dependencies"], [6])
        other = one.replace("draw(pad[0])", "draw(pad[1])")
        self.assertEqual(fact(other, **ASK)["dependencies"], [4])
        more = one.replace("    draw", "    if x:\n        pad[0] = 0\n    draw")
        f = fact(more, **ASK)
        self.assertEqual((f["valueDependencies"], f["conditionDependencies"]), ([5], [3]))
        clear = more.replace("    draw", "    b[0] = z\n    draw")
        self.assertEqual(fact(clear, **ASK)["dependencies"], [4])

    def test_dictionary_and_calls(self):
        src = DRAW.replace("[x, z]", "{'tint':x}").replace("[0]", "['tint']")
        src = src.replace("draw(pad['tint'])", "paint(pad)\ndef paint(p): draw(p['tint'])")
        f = fact(src, conditions="definitions", **FIELDS)
        self.assertEqual(f["dependencies"], [6], f)
        self.assertEqual(f["conditionDependencies"], [2])
        self.assertFalse(select(review_page(src, conditions="definitions", **FIELDS), QUEUE)[0])

    def test_java_guard_and_dynamic_indices(self):
        h = "class P { int sketch(int x,int y){int[] a={x,y};if(x>1){a[0]=y;}else{a[0]=4;}"
        f = returned("P.java", h, "a[0]")
        self.assertEqual((f["valueDependencies"], f["conditionDependencies"]), ([2], [1]))
        for change in ("b[y]=z", "b[0]+=y", "touch(b)", "return", "b=[x,y]", "b[0]=factory()"):
            self.assertEqual(fact(DRAW.replace("b[0] = z", change), **ASK)["comparison"], "unknown", change)
        self.assertEqual(fact(DRAW.replace("if y:", "while y:"), **ASK)["comparison"], "unknown")

    def test_review_fails_closed_if_an_arm_is_missing(self):
        page = review_page(DRAW, **ASK)
        for damage in (lambda r: r.pop("valueCount"), lambda r: r["edges"].pop(),
                       lambda r: r["edges"][1].pop("definition")):
            result = deepcopy(page)
            damage(result["items"][0]["after"]["facts"][FACT]["nodes"][0])
            self.assertTrue(select(result, QUEUE)[0])
