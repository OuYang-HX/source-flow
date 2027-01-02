"""Track exact row indices passed to palette helpers."""

from unittest import TestCase

from jstring import Inspector, Request
from tests.test_sharing_helpers import ARGS, CALL, FACT, drawing


TINT = "def tint(p, q, i):\n    q[i] = p[i]\n"


class SharingIndex(TestCase):
    def check(self, source, expected, path="Page.py"):
        start = source.encode().index(CALL.encode())
        request = Request(path, start, start + len(CALL), FACT, ARGS)
        fact = Inspector({path: source}).decide(request).answer["facts"][FACT]
        if expected is None:
            self.assertEqual(fact["comparison"], "unknown")
        else:
            self.assertEqual(fact["comparison"], "present" if expected == "nested" else "absent")
            self.assertEqual(fact["relation"], expected)

    def test_python_scalar_selects_which_write_survives(self):
        for index, expected in ((0, "separate"), (1, "nested")):
            with self.subTest(index=index):
                self.check(drawing(TINT, [f"row = {index}", "tint(a,b,row)", "b[0] = [8]"]), expected)

    def test_python_index_from_integer_list(self):
        self.check(drawing(TINT, ["rows = [1, 0]", "tint(a,b,rows[0])", "b[0] = [9]"]), "nested")

    def test_java_forwarder_swaps_row_parameters(self):
        self.check("""class Page {
    static void tint(int[][] p, int[][] q, int dst, int src) { q[dst] = p[src]; }
    static void frame(int[][] p, int[][] q, int i, int j) { tint(p,q,j,i); }
    static void paint() {
        int[][] a = new int[][]{new int[]{1}, new int[]{2}};
        int[][] b = new int[][]{new int[]{3}, new int[]{4}};
        frame(a,b,0,1);
        b[0] = new int[]{5};
        a[1] = new int[]{6};
        emit(a,b);
    }
}""", "nested", "Page.java")

    def test_javascript_returned_index(self):
        self.check("""function row(i) { return i; }
function tint(p, q, i) { q[row(i)] = p[0]; }
function paint() {
    let a = [[1], [2]];
    let b = [[3], [4]];
    tint(a,b,1);
    b[1] = [7];
    emit(a,b);
}""", "separate", "Page.js")

    def test_typescript_literal_arithmetic(self):
        self.check("""function tint(p: number[][], q: number[][], i: number): void {
    q[i] = p[1 - 1];
}
function paint(): void {
    let a: number[][] = [[1], [2]];
    let b: number[][] = [[3], [4]];
    tint(a,b,0 + 1);
    a[1] = [8];
    b[0] = [9];
    emit(a,b);
}""", "nested", "Page.ts")

    def test_go_slice_row_from_local(self):
        self.check("""package art
func tint(p [][]int, q [][]int, i int) { q[i] = p[i] }
func paint() {
    a := [][]int{[]int{1}, []int{2}}
    b := [][]int{[]int{3}, []int{4}}
    row := 1
    tint(a,b,row)
    b[0] = []int{5}
    emit(a,b)
}
""", "nested", "page.go")

    def test_negative_index_is_outside_the_contract(self):
        self.check(drawing(TINT, ["tint(a,b,0 - 1)"]), None)

    def test_unbound_input_index(self):
        source = drawing(TINT, ["tint(a,b,row)"]).replace("def paint():", "def paint(row):")
        self.check(source, None)

    def test_last_row_with_builtin_length(self):
        src = drawing(TINT, ["tint(a,b,len(a) - 1)", "b[0] = [7]"])
        self.check(src, "nested")
        self.check("def len(x):\n    return 1\n" + src, "separate")
        self.check(src.replace("len(a)", "len(a[0][0])"), None)
        self.check("""function paint(){
    let a = [[1],[2]];
    let b = [[3],[4]];
    b[b.length - 1] = a[0];
    b[0] = [5];
    emit(a,b);
}""", "nested", "Page.js")
        self.check("""class Page { static void paint(){
    int[][] a = {{1},{2}};
    int[][] b = {{3},{4}};
    b[b.length - 1] = a[0];
    b[0] = new int[]{5};
    emit(a,b);
}}""", "nested", "Page.java")
        self.check("""package art
func paint(){
    a := [][]int{[]int{1}, []int{2}}
    b := [][]int{[]int{3}, []int{4}}
    b[len(b)-1] = a[0]
    b[0] = []int{5}
    emit(a,b)
}
""", "nested", "page.go")

    def test_reassignment_invalidates_an_old_index(self):
        for value, expected in (("0", "separate"), ("1", "nested"), ("[0]", None), ("9", None)):
            source = drawing(TINT, ["rows = [1]", "rows[0] = " + value,
                                     "tint(a,b,rows[0])", "b[0] = [9]"])
            self.check(source, expected)

    def test_only_required_ordinals_are_exposed_and_replayed(self):
        from jstring.review import review
        from jstring.review_queue import select
        from jstring.shape_schema import digest
        from tests.test_review_contract import record
        src = drawing(TINT, ["rows = [0, 44]", "tint(a,b,rows[0])", "b[0] = [73]"])
        data = review(None, {"page.py":src.encode()}, [record("page.py",src,CALL)],
                      facts=FACT, contract=ARGS, whole_match=True)
        self.assertFalse(select(data, "object-sharing")[0])
        f = data["items"][0]["after"]["facts"][FACT]
        trace = f["helperTrace"]
        self.assertEqual(str(trace).count("'ordinal':"), 1)
        term = trace["steps"][2]["value"]["items"][0]
        self.assertEqual(term["ordinal"], 0)
        term["ordinal"] = 1
        f["evidenceTag"] = digest({k:v for k,v in f.items() if k != "evidenceTag"})
        self.assertTrue(select(data, "object-sharing")[0])
