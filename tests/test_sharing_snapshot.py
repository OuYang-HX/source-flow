"""Compare drawing rows after a helper in a separate supplied file."""

from unittest import TestCase

from jstring import Inspector, Request
from tests.test_sharing_helpers import ARGS, CALL, FACT


OPTIONS = dict(ARGS, helpers="snapshot")
BOARD = "art/board.py"
BRUSH = "art/brush.py"
PAINT = """from brush import tint
def paint():
    a = [[1]]
    b = [[2], [3]]
    tint(a,b)
    emit(a,b)
"""
TINT = "def tint(p, q):\n    q[0] = p[0]\n"
GO = """package art
func paint() {
    a := [][]int{[]int{1}}
    b := [][]int{[]int{2}, []int{3}}
    tint(a,b)
    emit(a,b)
}
"""
GO_TINT = "package art\nfunc tint(p [][]int, q [][]int) { q[0] = p[0] }\n"


def drawings():
    yield BOARD, PAINT, BRUSH, TINT
    yield "art/board.go", GO, "art/brush.go", GO_TINT
    yield "art/Board.java", """package art;
import tones.Brush;
class Board {
    static void paint() {
        int[][] a = new int[][]{new int[]{1}};
        int[][] b = new int[][]{new int[]{2}, new int[]{3}};
        Brush.tint(a,b);
        emit(a,b);
    }
}""", "tones/Brush.java", """package tones;
public class Brush {
    public static void tint(int[][] p, int[][] q) { q[0] = p[0]; }
}"""
    for ext in ("js", "ts", "tsx", "ets"):
        array, void = ("", "") if ext == "js" else (": number[][]", ": void")
        board = f'''import {{ tint }} from "./brush";
function paint(){void} {{
    let a{array} = [[1]];
    let b{array} = [[2], [3]];
    tint(a,b);
    emit(a,b);
}}'''
        brush = f"export function tint(p{array}, q{array}){void} {{ q[0] = p[0]; }}"
        yield "art/board." + ext, board, "art/brush." + ext, brush


class SharingSnapshot(TestCase):
    def check(self, files, relation, path=BOARD):
        start = files[path].encode().index(CALL.encode())
        req = Request(path, start, start + len(CALL), FACT, OPTIONS)
        fact = Inspector(files).decide(req).answer["facts"][FACT]
        if relation is None:
            self.assertEqual(fact["comparison"], "unknown")
        else:
            self.assertEqual(fact["comparison"], "present" if relation == "nested" else "absent")
            self.assertEqual(fact["relation"], relation)

    def test_only_the_borrowed_row_changes_between_snapshots(self):
        for path, board, sibling, brush in drawings():
            for row, relation in (("p[0]", "nested"), ("q[1]", "separate")):
                with self.subTest(path=path, row=row):
                    self.check({path: board, sibling: brush.replace("p[0]", row)}, relation, path)

    def test_missing_import_and_shadowed_helper(self):
        self.check({BOARD: PAINT, "other/brush.py": TINT}, None)
        shadowed = PAINT.replace("    tint(a,b)", "    tint = b\n    tint(a,b)")
        self.check({BOARD: shadowed, BRUSH: TINT}, None)

    def test_duplicate_go_declarations(self):
        self.check({"art/board.go": GO, "art/brush.go": GO_TINT, "art/ink.go": GO_TINT},
                   None, "art/board.go")

    def test_returned_list_can_carry_a_shared_row(self):
        board = PAINT.replace("    b = [[2], [3]]\n    tint(a,b)", "    b = tint(a)")
        for expression, expected in (("[p[0]]", "nested"), ("[[1]]", "separate")):
            with self.subTest(expression=expression):
                brush = f"def tint(p):\n    return {expression}\n"
                self.check({BOARD: board, BRUSH: brush}, expected)

    def test_second_hop_reorders_parameters(self):
        wrapper = "from ink import stroke\ndef tint(p, q):\n    stroke(q,p)\n"
        leaf = "def stroke(dst, src):\n    dst[1] = src[0]\n"
        self.check({BOARD: PAINT, BRUSH: wrapper, "art/ink.py": leaf}, "nested")
