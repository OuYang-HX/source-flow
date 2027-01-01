"""Zero-test rows for paired drawing arrays and counted paint strips."""

from unittest import TestCase

from jstring import Inspector, Request


SHARING = dict(branches="zero-tests", selection="argument", originArgument=0, argument=1)
COUNTED = dict(branches="zero-tests", selection="argument", model="counted",
               start=1, marker=0, countArgument=1)


def observe(path, source, counted=False):
    start = source.encode().index(b"emit(")
    if counted:
        start += len(b"emit(")
        req = Request(path, start, start + 1, "sequence_boundary", COUNTED)
        fact = "sequence_boundary"
    else:
        req = Request(path, start, start + len(b"emit(a,b)"), "object_sharing", SHARING)
        fact = "object_sharing"
    return Inspector({path: source}).decide(req).answer["facts"][fact]


class StorageBranches(TestCase):
    def check(self, path, source, count, reached, matching, *, counted=False):
        f = observe(path, source, counted)
        self.assertEqual(f["comparison"], "present" if matching else "absent", f.get("reasons"))
        self.assertEqual(f["inputCount"], count)
        self.assertEqual(f["reachedRows"], reached)
        self.assertEqual(f["matchingRows"], matching)

    def test_python_correlated_rebinding(self):
        src = """def draw(flag):
    a = [1, 2]
    b = [3, 4]
    spare = b
    if flag == 0:
        b = a
    if flag == 0:
        b = spare
    emit(a,b)
"""
        self.check("strip.py", src, 2, [0, 1], [])
        other = src.replace("if flag == 0:\n        b = spare", "if flag != 0:\n        b = spare")
        self.check("strip.py", other, 2, [0, 1], [0])

    def test_python_observation_inside_second_guard(self):
        src = """def draw(flag, side):
    a = [1]
    b = [2]
    if flag == 0:
        b = a
    if side != 0:
        emit(a,b)
"""
        self.check("strip.py", src, 4, [2, 3], [2])

    def test_unknown_arm_or_mutated_parameter_cannot_prove_separation(self):
        for edit in ("b = blend(a)", "flag = 1"):
            with self.subTest(edit=edit):
                src = ("def draw(flag):\n    a = [1]\n    b = [2]\n"
                       f"    if flag != 0:\n        {edit}\n    emit(a,b)\n")
                self.assertEqual(observe("strip.py", src)["comparison"], "unknown")

    def test_native_pointer_rebinding(self):
        src = """void draw(int flag) {
    int base[2] = {1,2};
    int spare[2] = {3,4};
    int *a = base;
    int *b = spare;
    if (flag == 0) { b = base; }
    if (flag != 0) { b = spare; }
    emit(a,b);
}
"""
        for path in ("strip.c", "strip.cpp"):
            with self.subTest(path=path):
                self.check(path, src, 2, [0, 1], [0])

    def test_java_count_and_marker_change_on_independent_rows(self):
        src = """class Page {
    static void draw(int flag, int side) {
        int[] a = new int[]{2, 5, 7, 0};
        if (flag == 0) { a[2] = 0; }
        if (side != 0) { a[0] = 1; }
        emit(a,a[0]);
    }
}
"""
        self.check("Page.java", src, 4, [0, 1, 2, 3], [0, 3], counted=True)

    def test_go_slice_writes_are_visible_through_the_original(self):
        src = """package paint
func draw(flag int) {
    a := []int{2,5,7,0}
    b := a
    if flag != 0 { b[2] = 0 }
    emit(a,a[0])
}
"""
        self.check("strip.go", src, 2, [0, 1], [1], counted=True)

    def test_rust_repeated_guard_repairs_the_count(self):
        src = """fn draw(flag: i32) {
    let mut a = [2, 5, 7, 0];
    if flag == 0 { a[2] = 0; }
    if flag == 0 { a[0] = 1; }
    emit(a,a[0]);
}
"""
        self.check("strip.rs", src, 2, [0, 1], [], counted=True)
