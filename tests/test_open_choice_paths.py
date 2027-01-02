"""Drawing titles reaching one linked observation after a local choice."""
from unittest import TestCase

from jstring.review_queue import select
from tests.test_linked_guard_review import BOARD, OPTIONS, PANEL, QUEUE, SRC, page, result


class OpenChoicePaths(TestCase):
    def check(self, body, expected):
        board = "from panel import paint\ndef draw(x,y):\n" + body
        report = page({BOARD: board, PANEL: SRC}, PANEL, "canvas.emit(title)",
                      dict(OPTIONS, joins="paths"))
        fact = result(report)
        self.assertEqual(fact["comparison"], expected, fact.get("reasons"))
        self.assertEqual(bool(select(report, QUEUE)[0]), expected != "absent")

    def test_fixed_per_branch_may_still_vary_at_the_join(self):
        body = """    if x == "dawn":
        local = "rose"
    else:
        local = "blue"
    paint(local)
"""
        self.check(body, "present")
        self.check(body.replace("blue", "rose"), "absent")

    def test_guard_constrains_the_copied_word(self):
        body = """    if x == "ink":
        local = x
    else:
        local = "ink"
    paint(local)
"""
        self.check(body, "absent")
        self.check(body.replace("local = x", "local = y"), "present")

    def test_two_fragments_follow_the_same_choice(self):
        body = """    if x == "sea":
        left = "wa"
        right = "ve"
    else:
        left = "w"
        right = "ave"
    local = left + right
    paint(local)
"""
        self.check(body, "absent")
        self.check(body.replace('"ave"', '"ide"'), "present")

    def test_copy_before_overwrite_keeps_the_earlier_value(self):
        body = """    if x == "warm":
        part = "r"
        first = part
        part = "ose"
    else:
        part = "ro"
        first = part
        part = "se"
    local = first + part
    paint(local)
"""
        self.check(body, "absent")
        self.check(body.replace('"se"', '"ck"'), "present")

    def test_parameter_reassignment_does_not_rewrite_the_guard(self):
        body = """    if x == "red":
        x = "blue"
    else:
        x = "blue"
    local = x
    paint(local)
"""
        self.check(body, "absent")
        self.check(body.replace('x = "blue"', 'x = "gold"', 1), "present")

    def test_returned_arm_has_no_observation(self):
        body = """    if x == "gold":
        local = x
    else:
        local = y
        return
    paint(local)
"""
        self.check(body, "absent")
        self.check(body.replace("        return\n", ""), "present")

    def test_no_input_reaches_the_join(self):
        self.check("""    if x == "ink":
        return
    if x != "ink":
        return
    local = "rose"
    paint(local)
""", "unknown")
