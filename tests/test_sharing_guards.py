"""Carry the same drawing switches across local helper frames."""

from unittest import TestCase

from jstring import Inspector, Request
from tests.test_object_writes import FACT as WRITES, LOCAL, TERM
from tests.test_sharing_helpers import ARGS, CALL, FACT


class SharingGuards(TestCase):
    def check(self, source, reached, matching, ext="py", branches="booleans", writes=False):
        path = "Page." + ext
        site, fact, base = (TERM, WRITES, LOCAL) if writes else (CALL, FACT, ARGS)
        start = source.encode().index(site.encode())
        req = Request(path, start, start + len(site), fact, dict(base, branches=branches))
        result = Inspector({path: source}).decide(req).answer["facts"][fact]
        self.assertEqual(result["comparison"], "present" if matching else "absent")
        self.assertEqual(result["reachedRows"], reached)
        self.assertEqual(result["matchingRows"], matching)

    def test_repeated_switch_restores_separation(self):
        source = """def tint(p, q, on):
    if on:
        q[0] = p[0]

def clear(q, on):
    if on:
        q[0] = [3]

def paint(day, warm):
    a = [[1]]
    b = [[2]]
    tint(a,b,day)
    clear(b,day)
    emit(a,b)
"""
        self.check(source, [0, 1, 2, 3], [])
        self.check(source.replace("clear(b,day)", "clear(b,warm)"), [0, 1, 2, 3], [1])

    def test_swapped_flags_and_helper_early_exit(self):
        source = """def tint(p, q, first, second):
    if not first or second:
        return
    q[0] = p[0]

def paint(day, warm):
    a = [[1]]
    b = [[2]]
    tint(a,b,warm,day)
    emit(a,b)
"""
        self.check(source, [0, 1, 2, 3], [2])

    def test_caller_and_returned_row_use_the_same_flag(self):
        source = """def choose(p, q, on):
    if on:
        return p
    return q

def paint(day, warm):
    a = [1]
    spare = [2]
    if not day:
        return
    b = choose(a,spare,warm)
    emit(a,b)
"""
        self.check(source, [1, 3], [3])
        self.check(source.replace("spare,warm)", "spare,day)"), [1, 3], [1, 3])

    def test_java_short_circuit_guard(self):
        self.check("""class Page {
    static void tint(int[][] p, int[][] q, boolean light, boolean dark) {
        if (light && !dark) {
            q[0] = p[0];
        }
    }
    static void paint(boolean day, boolean warm) {
        int[][] a = new int[][]{new int[]{1}};
        int[][] b = new int[][]{new int[]{2}};
        tint(a,b,day,warm);
        emit(a,b);
    }
}""", [0, 1, 2, 3], [1], "java")

    def test_ecma_conditional_return(self):
        for ext in ("js", "ts", "tsx", "ets"):
            array, flag, void = ("", "", "") if ext == "js" else (": number[]", ": boolean", ": void")
            with self.subTest(ext=ext):
                self.check(f"""function choose(p{array}, q{array}, on{flag}){array} {{
    if (!on) {{
        return p;
    }}
    return q;
}}
function paint(day{flag}){void} {{
    let a{array} = [1];
    let spare{array} = [2];
    let b{array} = choose(a,spare,day);
    emit(a,b);
}}""", [0, 1], [0], ext)

    def test_go_zero_test_exits_only_the_helper(self):
        source = """package art
func tint(p [][]int, q [][]int, tone int) {
    if tone == 0 {
        return
    }
    q[0] = p[0]
}
func paint(x int) {
    a := [][]int{[]int{1}}
    b := [][]int{[]int{2}}
    tint(a,b,x)
    emit(a,b)
}
"""
        self.check(source, [0, 1], [1], "go", "zero-tests")
        self.check(source.replace("==", "!="), [0, 1], [0], "go", "zero-tests")

    def test_conditional_writer_after_seal(self):
        source = """def edit(row, on):
    if on:
        row[0] = 9

def paint(day):
    a = [1]
    seal(a)
    edit(a,day)
    emit(a)
"""
        self.check(source, [0, 1], [1], writes=True)
        self.check(source.replace("if on:", "if on == 0:"), [0, 1], [0],
                   branches="zero-tests", writes=True)
