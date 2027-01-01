"""A drawing with no input contributes one execution per incoming route."""

from unittest import TestCase

from jstring import Inspector
from tests.test_range_reverse_modules import VIEW
from tests.test_range_reverse_native import observe


LIMITS = dict(minParameter=10, maxParameter=20, minAllowed=0, maxAllowed=4)


def drawings():
    yield ("art/Board.java", "art/Hue.java",
           "package art; class Board { static void draw() { int ink = 2; Hue.view(ink + 3); } }",
           "package art; class Hue { static void view(int t) { emit(t); } }")
    yield ("art/board.py", "art/hue.py",
           "from hue import view\ndef draw():\n    ink = 2\n    view(ink + 3)\n", VIEW)
    yield ("art/board.go", "art/hue.go",
           "package art\nfunc draw() { ink := 2; view(ink + 3) }\n",
           "package art\nfunc view(t int) { emit(t) }\n")
    yield ("art/lib.rs", "art/hue.rs",
           "mod hue; fn draw() { let ink = 2; hue::view(ink + 3); }",
           "pub fn view(t: i32) { emit(t); }")
    for ext, signature in (("c", "void draw(void)"), ("cpp", "void draw()")):
        yield ("art/board." + ext, "art/hue." + ext,
               "void view(int t); " + signature + " { int ink = 2; view(ink + 3); }",
               "void view(int t) { emit(t); }")
    for ext in ("js", "ts", "tsx", "ets"):
        number, void = ("", "") if ext == "js" else (": number", ": void")
        yield ("art/board." + ext, "art/hue." + ext,
               f'import {{ view }} from "./hue"; function draw(){void} {{ view(2 + 3); }}',
               f"export function view(t{number}){void} {{ emit(t); }}")


def inspect_board(board, target="art/hue.py", body=VIEW, root="art/board.py"):
    return observe(Inspector({root: board, target: body}), target, body, **LIMITS)


class ConstantRoots(TestCase):
    def test_closed_root_has_no_synthetic_parameter_in_ten_languages(self):
        for root, target, board, body in drawings():
            with self.subTest(root=root):
                f = inspect_board(board, target, body, root)
                self.assertEqual(f["comparison"], "present", f.get("reasons"))
                self.assertEqual(f["inputCountByRoute"], [1])
                self.assertEqual(f["reachedByRoute"], [1])
                self.assertEqual((f["reached"], f["above"]), (1, 1))
                self.assertEqual(f["pieces"], [[0, None, None, 0, 5]])

    def test_closed_and_open_roots_keep_distinct_domains(self):
        board = """from hue import view
def draw():
    view(3)
def stroke(x):
    view(x - 10)
"""
        f = inspect_board(board)
        self.assertEqual(f["comparison"], "present", f.get("reasons"))
        self.assertCountEqual(f["inputCountByRoute"], [1, 11])
        self.assertEqual(f["reachedByRoute"], f["inputCountByRoute"])
        self.assertEqual((f["reached"], f["above"]), (12, 6))
        fixed = f["inputCountByRoute"].index(1)
        self.assertCountEqual(f["pieces"], [[fixed, None, None, 0, 3], [1 - fixed, 10, 20, 1, -10]])

    def test_two_fixed_calls_each_contribute_once(self):
        board = "from hue import view\ndef draw():\n    view(1)\ndef mark():\n    view(4)\n"
        f = inspect_board(board)
        self.assertEqual(f["comparison"], "absent", f.get("reasons"))
        self.assertEqual(f["inputCountByRoute"], [1, 1])
        self.assertEqual(f["reachedByRoute"], [1, 1])
        self.assertEqual((f["reached"], f["minimum"], f["maximum"]), (2, 1, 4))

    def test_unproved_effect_or_argument_keeps_the_observation_unknown(self):
        # An earlier marker call has no effect or return guarantee here.
        for body in ("blend()\n    view(2)", "view(1)\n    view(4)", "view(tint())", "view(missing)"):
            with self.subTest(body=body):
                board = "from hue import view\ndef draw():\n    " + body + "\n"
                self.assertEqual(inspect_board(board)["comparison"], "unknown")
