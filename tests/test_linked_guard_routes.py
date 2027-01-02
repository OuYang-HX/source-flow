"""Compare reachable titles within each drawing route independently."""
from unittest import TestCase

from jstring import Inspector, Request


FACT = "argument_language"
OPTIONS = dict(inputs="open", model="text", question="changes", selection="argument",
               linkage="snapshot", conditions="linked", guardInputs="parameters")
PANEL = "def paint(title):\n    emit(title)\n"


def observe(board, panel=PANEL):
    path = "art/panel.py"
    files = {path: panel, "art/board.py": "from panel import paint\n" + board}
    start = panel.encode().index(b"emit(title)") + len(b"emit(")
    item = Request(path, start, start + len(b"title"), FACT, OPTIONS)
    return Inspector(files).decide(item).answer["facts"][FACT]


class LinkedGuardRoutes(TestCase):
    def check(self, fact, comparison, *outcomes):
        self.assertEqual(fact["comparison"], comparison, fact.get("reasons"))
        self.assertCountEqual(fact["outcomes"], outcomes)

    def test_distinct_fixed_titles_are_not_compared_across_routes(self):
        board = """def warm(tone):
    if tone == "rose":
        paint(tone)
def cool(tint):
    if tint == "blue":
        paint(tint)
"""
        self.check(observe(board), "absent", "stable", "stable")
        opened = board.replace('tint == "blue"', 'tint != "blue"')
        self.check(observe(opened), "present", "stable", "variable")

    def test_two_levels_restrict_one_origin(self):
        board = """def draw(shade):
    if shade == "red" or shade == "gold":
        paint(shade)
"""
        panel = """def paint(title):
    if title == "gold" or title == "blue":
        emit(title)
"""
        # Only gold passes both guards.
        self.check(observe(board, panel), "absent", "stable")
        self.check(observe(board, panel.replace("blue", "red")), "present", "variable")

    def test_guard_only_parameter_does_not_vary_the_title(self):
        board = """def draw(frame, tone):
    if frame == "round":
        paint(tone)
"""
        self.check(observe(board), "present", "variable")
        fixed = board.replace("paint(tone)", 'paint("gold")')
        self.check(observe(fixed), "absent", "stable")

    def test_two_sites_in_one_caller_keep_their_own_guards(self):
        board = """def draw(tone):
    if tone == "blue":
        paint(tone)
    else:
        paint("rose")
"""
        self.check(observe(board), "absent", "stable", "stable")
        self.check(observe(board.replace('paint("rose")', "paint(tone)")),
                   "present", "stable", "variable")

    def test_unreachable_route_and_no_reachable_routes(self):
        panel = """def paint(title):
    if title == "blue":
        emit(title)
"""
        board = """def warm():
    paint("rose")
def cool():
    paint("blue")
"""
        self.check(observe(board, panel), "absent", "unreachable", "stable")
        blocked = observe(board.replace("blue", "green"), panel)
        self.assertEqual(blocked["comparison"], "unknown")
