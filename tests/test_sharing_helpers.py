"""Local drawing helpers share a heap, but not their callers' variable bindings."""

from unittest import TestCase

from jstring import Inspector, Request
from tests.test_object_sharing import FACT


ARGS = dict(selection="argument", originArgument=0, argument=1, helpers="locals")
CALL = "emit(a,b)"


def drawing(helpers, steps, last=CALL):
    body = ["a = [[1], [2]]", "b = [[3], [4]]", *steps, last]
    return helpers + "\ndef paint():\n    " + "\n    ".join(body) + "\n"


class SharingHelpers(TestCase):
    def check(self, source, relation, path="Page.py", selected=CALL, options=ARGS):
        start = source.encode().index(selected.encode())
        request = Request(path, start, start + len(selected.encode()), FACT, options)
        fact = Inspector({path: source}).decide(request).answer["facts"][FACT]
        if relation is None:
            self.assertEqual(fact["comparison"], "unknown")
        else:
            self.assertEqual(fact["comparison"], "absent" if relation == "separate" else "present")
            self.assertEqual(fact["relation"], relation)

    def test_nested_write_and_parameter_rebinding(self):
        for statement, expected in (("q[0] = p[0]", "nested"), ("q = p", "separate")):
            with self.subTest(statement=statement):
                helper = "def tint(p, q):\n    " + statement + "\n"
                self.check(drawing(helper, ["tint(a,b)"]), expected)

    def test_alias_and_forwarder_observe_writes_in_order(self):
        helpers = """def tint(p, q):
    brush = q
    brush[1] = p[0]

def frame(left, right):
    tint(right, left)

def reset(dst):
    dst[1] = [8]
"""
        self.check(drawing(helpers, ["reset(b)", "frame(b,a)"]), "nested")
        self.check(drawing(helpers, ["frame(b,a)", "reset(b)"]), "separate")

    def test_same_object_in_both_slots_sees_prior_write(self):
        helper = """def shift(p, q):
    p[0] = [9]
    q[1] = q[0]
"""
        # Both shared children disappear because q reads the new first child.
        self.check(drawing(helper, ["b[0] = a[0]", "b[1] = a[1]", "shift(b,b)"]), "separate")

    def test_return_after_fresh_allocation_per_invocation(self):
        helper = "def refill(dst):\n    dst[0] = [7]\n"
        src = drawing(helper, ["refill(a)", "refill(b)"], "return b")
        self.check(src, "separate", selected="return b",
                   options=dict(origin="a", selection="return", helpers="locals"))

    def test_unresolved_recursive_and_invalid_index(self):
        for body in ("fog(p,q)", "tint(q,p)", "q[2] = p[0]"):
            with self.subTest(body=body):
                helper = "def tint(p, q):\n    " + body + "\n"
                self.check(drawing(helper, ["tint(a,b)"]), None)

    def test_array_and_slice_helpers(self):
        sources = {
            "Page.java": """class Page {
    static void tint(int[][] p, int[][] q) { q[0] = p[0]; }
    static void paint() {
        int[][] a = new int[][]{new int[]{1}};
        int[][] b = new int[][]{new int[]{2}};
        tint(a,b);
        emit(a,b);
    }
}""",
            "Page.js": """function tint(p, q) { q[0] = p[0]; }
function paint() { let a = [[1]]; let b = [[2]]; tint(a,b); emit(a,b); }""",
            "Page.ts": """function tint(p: number[][], q: number[][]): void { q[0] = p[0]; }
function paint(): void {
    let a: number[][] = [[1]];
    let b: number[][] = [[2]];
    tint(a,b);
    emit(a,b);
}""",
            "page.go": """package art
func tint(p [][]int, q [][]int) { q[0] = p[0] }
func paint() {
    a := [][]int{[]int{1}}
    b := [][]int{[]int{2}}
    tint(a,b)
    emit(a,b)
}
""",
        }
        for path, source in sources.items():
            with self.subTest(path=path):
                self.check(source, "nested", path)
