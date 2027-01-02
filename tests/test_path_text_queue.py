"""Pair the same panel observation while editing only its drawing caller."""
from unittest import TestCase

from jstring.review import review
from jstring.review_queue import select
from tests.test_review_contract import record
from tests.test_word_flags import BASE, BOARD, FACT, PANEL, SRC


OPTIONS = dict(BASE, flags="booleans")
CALL = "canvas.emit(title)"
QUEUE = "text-change"


def pair(before, after):
    def snapshot(body):
        board = ("from panel import paint\ndef draw(day: bool, x: str):\n    "
                 + body.replace("\n", "\n    ") + "\n")
        return {PANEL: SRC.encode(), BOARD: board.encode()}

    return review(snapshot(before), snapshot(after), [record(PANEL, SRC, CALL)],
                  before_records=[record(PANEL, SRC, CALL)], whole_match=True,
                  facts=FACT, contract=OPTIONS, align_text_origins=True)


class PathTextQueue(TestCase):
    def check(self, before, after, expected):
        report = pair(before, after)
        item, = report["items"]
        self.assertEqual(item["textDelta"]["comparison"], expected)
        self.assertEqual(bool(select(report, QUEUE)[0]), expected != "equal")

    def test_open_word_survives_a_local_copy(self):
        self.check("paint(x)", "title = x\npaint(title)", "equal")

    def test_formatting_preserves_the_prefix(self):
        self.check('paint("a" + x)', 'paint(f"a{x}")', "equal")

    def test_equivalent_branch_rewrite(self):
        self.check('paint("rose" if day else "blue")',
                   'paint("blue" if not day else "rose")', "equal")

    def test_same_two_colors_but_opposite_choices(self):
        self.check('paint("rose" if day else "blue")',
                   'paint("blue" if day else "rose")', "changed")

    def test_equal_text_on_arrival_but_different_arrival_sets(self):
        self.check("if day:\n    paint(x)", "if not day:\n    paint(x)", "changed")

    def test_moving_the_prefix_after_an_open_word(self):
        self.check('paint("a" + x)', 'paint(x + "a")', "changed")

    def test_missing_helper_or_incomplete_definition_cannot_defer(self):
        for body in ("paint(label(x))", "if day:\n    title = x\npaint(title)"):
            with self.subTest(body=body):
                self.assertTrue(select(pair("paint(x)", body), QUEUE)[0])
