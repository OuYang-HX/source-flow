"""Separate the words controlling a drawing from the words it prints."""
from copy import deepcopy
from unittest import TestCase

from tests import test_argument_transfer as transfer
from tests.test_argument_language import QUEUE, decision, report, select
from tests.test_word_conditions import ANY, result
from tests.test_word_identity import RAW

LOCAL = dict(RAW, letters="ab", conditions="local", guardInputs="parameters")
PANEL = 'def paint(x,y):\n    if x == "a":\n        draw(y)\n'
STRIP = 'def strip(g,v):\n    if g == "a":\n        draw(v)\n'


class GuardInputs(TestCase):
    def test_only_reach_depends_on_first_input(self):
        page = report(PANEL, "draw(y)", LOCAL)
        f = result(page)
        self.assertEqual(f["comparison"], "absent")
        self.assertEqual((f["dataMasks"], f["guardMasks"], f["usedMask"]), ([2], [1], 3))
        self.assertFalse(select(page, QUEUE)[0])
        other = report(PANEL, "draw(y)", dict(LOCAL, inputMask=2))
        self.assertEqual(result(other)["comparison"], "present")
        self.assertTrue(select(other, QUEUE)[0])

    def test_same_word_fills_both_formals(self):
        src = STRIP + "def paint(x): strip(x,x)\n"
        page = report(src, "draw(v)", LOCAL)
        f = result(page)
        self.assertEqual((f["dataMasks"], f["guardMasks"], f["usedMask"]), ([1], [1], 1))
        self.assertEqual(f["cardinality"], [1])
        self.assertFalse(select(page, QUEUE)[0])

    def test_call_rows_keep_constant_guards_separate(self):
        src = STRIP + 'def paint(x,y):\n    strip("b",x)\n    strip("a",y)\n'
        page = report(src, "draw(v)", LOCAL)
        f = result(page)
        self.assertEqual(f["dataMasks"], [1, 2])
        self.assertEqual(f["guardMasks"], [0, 0])
        self.assertEqual(f["outcomes"], ["unreachable", "stable"])
        self.assertFalse(select(page, QUEUE)[0])

    def test_length_and_prefix_reuse_one_guard_parameter(self):
        src = PANEL.replace('x == "a"', 'len(x) == 1 and x.startswith("a")')
        page = report(src, "draw(y)", dict(LOCAL, conditions="lengths"))
        f = result(page)
        self.assertEqual(len(f["guards"]["parameters"]), 1)
        self.assertEqual(f["guardMasks"], [1])
        self.assertFalse(select(page, QUEUE)[0])

    def test_dfa_local_mode_remains_opt_in(self):
        src = PANEL.replace('x == "a"', 'x == "a" and y == "a"')
        page = report(src, "draw(y)", dict(ANY, guardInputs="parameters"))
        self.assertEqual(result(page)["outcomes"], ["never"])
        self.assertFalse(select(page, QUEUE)[0])
        old = report(src, "draw(y)", ANY)
        self.assertEqual(result(old)["comparison"], "unknown")
        self.assertTrue(select(old, QUEUE)[0])

    def test_transfer_where_reads_data_but_is_not_a_local_guard(self):
        src = 'def paint(x,y,z):\n    if x == "blue":\n        draw(y,z)\n'
        options = dict(transfer.RULE, conditions="local", guardInputs="parameters")
        page = transfer.report(src, "draw(y,z)", options)
        f = transfer.result(page)
        self.assertEqual((f["dataMasks"], f["guardMasks"], f["usedMask"]), ([6], [1], 7))
        self.assertEqual(f["admitted"], [True])
        self.assertEqual(f["transferred"], [False])
        self.assertFalse(select(page, transfer.QUEUE)[0])
        other = transfer.report(src, "draw(y,z)", dict(options, inputMask=4))
        self.assertEqual(transfer.result(other)["transferred"], [True])
        self.assertTrue(select(other, transfer.QUEUE)[0])

    def test_replay_checks_guard_nodes_and_masks(self):
        original = report(PANEL, "draw(y)", LOCAL)
        self.assertFalse(select(original, QUEUE)[0])
        for edit in (lambda f: f.update(dataMasks=[1]), lambda f: f.update(guardMasks=[0]),
                     lambda f: f.update(usedMask=2), lambda f: f["guards"].update(parameters=[]),
                     lambda f: f["guards"]["parameters"].append(9999)):
            altered = deepcopy(original)
            edit(result(altered))
            self.assertTrue(select(altered, QUEUE)[0])

    def test_other_selected_guard_can_constrain_a_data_word(self):
        # x is only a condition input. With x and y both free, either
        # choice of y can be observed by moving x in tandem.
        src = PANEL.replace('x == "a"', '(x == "a" and y == "a") or (x == "b" and y == "b")')
        for mask, value in ((1, "absent"), (2, "absent"), (3, "present")):
            page = report(src, "draw(y)", dict(LOCAL, inputMask=mask))
            self.assertEqual(result(page)["comparison"], value)
            self.assertEqual(bool(select(page, QUEUE)[0]), value == "present")

    def test_literal_and_typed_guard(self):
        src = PANEL.replace("draw(y)", 'draw("ink")')
        r = report(src, '"ink"', dict(LOCAL, selection="argument"))
        self.assertEqual(result(r)["dataMasks"], [0])
        self.assertFalse(select(r, QUEUE)[0])
        r = report(src.replace("(x,y)", "(x: int,y)"), 'draw("ink")', LOCAL)
        self.assertEqual(result(r)["comparison"], "unknown")

    def test_rewritten_parameter_and_invalid_options(self):
        src = PANEL.replace("    if", "    x = y\n    if")
        page = report(src, "draw(y)", LOCAL)
        self.assertEqual(result(page)["comparison"], "unknown")
        self.assertTrue(select(page, QUEUE)[0])
        for options in (dict(RAW, guardInputs="parameters"), dict(LOCAL, guardInputs=True),
                        dict(LOCAL, guardInputs="locals")):
            self.assertEqual(decision(PANEL, "draw(y)", options).reason.value, "invalid_input")
        with self.assertRaises(ValueError):
            transfer.report(options=dict(transfer.RULE, guardInputs="parameters"))
