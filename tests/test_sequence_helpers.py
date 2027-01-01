"""Local drawing helpers and the caller's first marker."""
from unittest import TestCase

from tests.test_sequence_boundary import COUNTED, TERMINATED, boundary, strip


class SequenceHelpers(TestCase):
    def check(self, source, comparison, first, path="strip.py", policy=TERMINATED):
        fact = boundary(source, dict(policy, helpers="locals"), path)
        self.assertEqual(fact["comparison"], comparison, fact.get("reasons"))
        self.assertEqual(fact["first"], first)

    def test_same_strip_through_two_formals(self):
        helper = "def tint(p,q):\n p[2]=0\n p[1]=q[2]\n p[2]=8\n"
        for edits in (" tint(a,a)\n", " b=a\n tint(a,b)\n"):
            with self.subTest(edits=edits):
                self.check(helper + strip("2,5,8", edits), "absent", 0)

    def test_swapped_strips_across_calls(self):
        helper = "def dab(p,q):\n p[1]=q[2]\n"
        edits = " b=[1,6,0]\n dab(b,a)\n"
        self.check(helper + strip("1,4,7", edits), "present", None)
        self.check(helper + strip("1,4,7", edits + " dab(a,b)\n"), "absent", 0)

    def test_two_literal_indices_and_new_values(self):
        helper = "def shade(p,i,tone):\n p[i]=tone\n"
        edits = " shade(a,1,6)\n shade(a,2,0)\n"
        self.check(helper + strip("1,0,8", edits), "absent", 1, policy=COUNTED)

    def test_nested_helpers_change_the_count(self):
        helpers = "def size(p):\n p[0]=1\ndef border(q):\n size(q)\n"
        self.check(helpers + strip("2,7,0", " border(a)\n"), "absent", 1, policy=COUNTED)

    def test_go_slice_shares_but_array_copies(self):
        source = """package art
func dab(p []int) { p[1]=0 }
func draw() int { a:=[]int{1,5,8}; dab(a); return a[0] }
"""
        self.check(source, "absent", 0, "strip.go")
        self.check(source.replace("[]int", "[3]int"), "present", None, "strip.go")

    def test_rust_mutable_borrow_and_value(self):
        source = """fn dab(p: &mut [i32; 3]) { p[2]=0; }
fn draw() -> i32 { let mut a=[1,5,8]; dab(&mut a); return a[0]; }
"""
        self.check(source, "absent", 1, "strip.rs")
        copied = source.replace("p: &mut ", "mut p: ").replace("dab(&mut a)", "dab(a)")
        self.check(copied, "present", None, "strip.rs")

    def test_java_static_array_helper(self):
        source = """class Strip {
    static void tint(int[] p) { p[1]=4; }
    static int draw() { int[] a = {1,0,8}; tint(a); return a[0]; }
}"""
        self.check(source, "present", None, "Strip.java")

    def test_unresolved_recursive_or_dynamic_edit(self):
        for helpers in ("", "def tint(p):\n tint(p)\n", "def tint(p):\n p[p[0]]=6\n"):
            with self.subTest(helpers=helpers):
                source = helpers + strip("1,0,8", " tint(a)\n")
                fact = boundary(source, dict(TERMINATED, helpers="locals"))
                self.assertEqual(fact["comparison"], "unknown")
