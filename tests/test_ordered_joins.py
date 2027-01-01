from copy import deepcopy
from itertools import product
from unittest import TestCase

from jstring.decision_errors import Exhausted, Unsupported
from jstring.operand_joins import _merge
from jstring.review_queue import select
from jstring.slot_influence import _columns, _ordered
from tests.test_argument_dependency import FACT, PATH, QUEUE, review_page
from tests.test_operand_joins import ASK
from tests.test_slot_influence import fact, result


SCREEN = """def sketch(x, y, z):
    pad = [x, 0]
    b = pad
    if x > 0:
        pad[0] = z
    else:
        pad[0] = 0
    if y > 0:
        b[0] = z
    if x > 0:
        b[1] = 2
    else:
        pad[0] = z + 0
    draw(b[0])
"""


class OrderedJoins(TestCase):
    def test_every_write_side_and_condition_in_the_bounded_domain(self):
        # Independent oracle: execute the abstract writes from oldest
        # to newest, versus visiting the graph from newest to oldest.
        for n in range(1, 9):
            assignments = list(product((False, True), repeat=n))
            for flags in product((False, True), repeat=n-1):
                cell = _merge(0, (1,), (0,))
                for i, yes in enumerate(flags, 1):
                    item = (i+1,)
                    cell = _merge(i, item, cell) if yes else _merge(i, cell, item)
                values = [[v] * len(assignments) for v, in cell.values]
                tests = [[row[i] for row in assignments] for i in cell.conditions]
                expected = []
                for row in assignments:
                    chosen = int(row[0])
                    for step, yes in enumerate(flags, 1):
                        if row[step] == yes:
                            chosen = step+1
                    expected.append(chosen)
                spec = dict(valueCount=len(values), writeOnTrue=list(cell.write_on_true))
                self.assertEqual(_ordered(spec, values+tests, "java"), expected)
        with self.assertRaises(Exhausted):
            _merge(8, (9,), cell)
        with self.assertRaises(Unsupported):
            _merge(1, None, cell)

    def test_correlated_aliases_fields_and_reset(self):
        self.assertEqual(fact(SCREEN)["comparison"], "stable")
        self.assertEqual(fact(SCREEN, mask=4)["comparison"], "changes")
        fields = SCREEN.replace("[x, 0]", "{'a':x, 'b':0}").replace("[0]", "['a']").replace("[1]", "['b']")
        self.assertEqual(fact(fields, storage="fields")["comparison"], "stable")
        self.assertEqual(fact(SCREEN.replace("z + 0", "z + 1"))["comparison"], "changes")
        clear = SCREEN.replace("    draw", "    if z:\n        b[0] = 3\n    else:\n        b[0] = 2\n    draw")
        self.assertEqual(fact(clear)["comparison"], "stable")
        self.assertEqual(fact(clear, mask=4)["comparison"], "changes")

    def test_extra_work_and_unknowns(self):
        src = "def sketch(x,y,z):\n    a = [1]\n" + "    if x:\n        a[0] = y\n" * 9 + "    draw(a[0])\n"
        self.assertEqual(result(src)["reason"], "exhausted")
        for bad in (SCREEN.replace("b[0] = z", "b[x] = z"), SCREEN.replace("z + 0", "borrow(z)")):
            self.assertEqual(fact(bad)["comparison"], "unknown")

    def test_malformed_evidence_and_evaluation_budget(self):
        text = SCREEN.replace("x > 0", "y > 0").replace("[x, 0]", "[1, 0]")
        page = review_page(text, **ASK)
        self.assertFalse(select(page, QUEUE)[0])
        g = page["items"][0]["after"]["facts"][FACT]
        self.assertEqual(g["nodes"][0]["writeOnTrue"], [False, True])
        with self.assertRaises(Exhausted):
            _columns(g, {PATH: text.encode()}, "python", 8 * len(g["nodes"]))
        for item in ([True], [False, 1], "no", None):
            copy = deepcopy(page)
            copy["items"][0]["after"]["facts"][FACT]["nodes"][0]["writeOnTrue"] = item
            self.assertTrue(select(copy, QUEUE)[0])
        for flags in ([], [1], [False, False]):
            with self.assertRaises(Unsupported):
                _ordered(dict(valueCount=3, writeOnTrue=flags), [[1]] * 5, "python")
