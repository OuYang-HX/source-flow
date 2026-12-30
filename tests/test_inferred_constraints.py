"""Normal Java integer results, distinct from the whole declared domain."""
import unittest

from jstring import Inspector
from jstring.inspection import STANDARD
from jstring.review import _Site

def marked(source, path="Pad.java", **others):
    before, focus, after = source.split("§")
    start = len(before.encode())
    data = {path: before+focus+after, **others}
    return Inspector(data), (path, start, start+len(focus.encode()))


def inspect(member):
    view, site = marked("abstract class Pad { "+member+" }")
    return view.at(*site, facts="inferred_constraints")["facts"]["inferred_constraints"]


class InferredConstraintsTests(unittest.TestCase):
    def test_type_alone_is_not_an_inferred_restriction(self):
        for token in ("byte", "short", "char", "int", "long"):
            with self.subTest(token=token):
                row = inspect(f"long f({token} x){{return §x§;}}")
                self.assertFalse(row["complete"], row)
                self.assertEqual(row["storageType"], token)
                self.assertNotIn("interval", row)
                self.assertNotIn("values", row)
                self.assertTrue(row["reasons"])

    def test_declaration_only_call_and_promotion(self):
        row = inspect("abstract byte stamp(); int f(){ return §stamp()§; }")
        self.assertFalse(row["complete"], row)
        self.assertEqual((row["storageType"], row["basis"]), ("byte", "type-only"))
        self.assertTrue(row["unresolvedCall"])
        row = inspect("abstract byte stamp(); int f(){ return §stamp()+1§; }")
        self.assertEqual((row["storageType"], row["basis"]), ("int", "narrower"))
        self.assertEqual(row["interval"], dict(lower=-127, upper=128))
        self.assertTrue(row["unresolvedCall"])
        self.assertIn("return type", {p["role"] for p in row["evidence"]})

    def test_unobserved_methods_and_arrays_do_not_get_a_signature(self):
        for m in ("int f(){return §missing()§;}",
                  "abstract int t()[]; int[] f(){return §t()§;}",
                  "abstract byte t(int x); int f(){return §t()§;}"):
            row = inspect(m)
            self.assertFalse(row["complete"], row)
            self.assertNotIn("interval", row)

    def test_conditional_promotion_and_cast_domain(self):
        row = inspect("long f(boolean a){return §(a ? 7 : -3)*2§;}")
        self.assertEqual((row["storageType"], row["values"]), ("int", [-6, 14]))
        row = inspect("int f(boolean b, byte x, short y){return §b ? x : y§;}")
        self.assertEqual(row.get("storageType"), "short")
        self.assertFalse(row["complete"])
        row = inspect("int f(long n){return §(byte)n§;}")
        self.assertEqual(row["basis"], "type-only")

    def test_shift_counts_are_masked_and_the_left_rank_matters(self):
        for code, upper in (("int f(int x){return §x >>> 60L§;}", 15),
                            ("long f(long x){return §x >>> -4§;}", 15),
                            ("int f(int x){return §x >>> 31§;}", 1)):
            row = inspect(code)
            self.assertEqual(row.get("interval"), dict(lower=0, upper=upper), row)

    def test_sparse_masks_are_may_sets_and_include_no_impossible_bits(self):
        for expr, expected in (("x & 6", [0, 2, 4, 6]), ("6 & x", [0, 2, 4, 6]),
                               ("x | -7", [-7, -5, -3, -1])):
            row = inspect("int f(int x){return §"+expr+"§;}")
            self.assertEqual(row.get("values"), expected, row)

    def test_diagonal_for_plain_primitive_reads_only(self):
        for expr, value in (("x-x", 0), ("x ^ (x)", 0), ("x/x", 1), ("x%x", 0)):
            row = inspect("int f(int x){return §"+expr+"§;}")
            self.assertEqual(row.get("values"), [value], row)
        for body in ("int f(int x,int y){return §x-y§;}",
                     "abstract int u(); int f(){return §u()-u()§;}",
                     "int f(){int x=0;return §x/x§;}", "int f(int k){ return §k/0§; }"):
            self.assertFalse(inspect(body)["complete"], body)
        self.assertEqual(inspect("int f(byte x){return §x*x§;}")["interval"], dict(lower=0, upper=16384))

    def test_remainder_sign_and_variable_denominator(self):
        self.assertEqual(inspect("int f(int k){return §k % 7§;}")["interval"], dict(lower=-6, upper=6))
        row = inspect("int f(boolean b){return §9 / (b ? 0 : 3)§;}")
        if row["complete"]:
            self.assertEqual(row["values"], [3])
        else:
            self.assertTrue(row["reasons"])
            self.assertNotIn("values", row)

    def test_safe_number_boundary(self):
        x = inspect("long f(){return §9007199254740993L§;}")
        self.assertFalse(x["complete"], x)
        self.assertNotIn("values", x)
        self.assertNotIn("interval", x)

    def test_separate_snapshot_and_public_copies(self):
        code = "class Pad { int f(int arg){ return §arg & 6§; } }"
        view, (f,a,b) = marked(code)
        def facts(v):
            return v.at(f,a,b,facts="inferred_constraints")["facts"]
        old = facts(view)
        r = old["inferred_constraints"]
        r["values"].clear()
        r["interval"].clear()
        r["evidence"].clear()
        self.assertEqual(facts(view)["inferred_constraints"]["values"], [0,2,4,6])
        current = view.updated({f: code.replace("§", "").replace("6", "3")})
        self.assertEqual(facts(current)["inferred_constraints"]["values"], [0,1,2,3])
        site = _Site(f, None, "expr", (a,b), (a,b), facts=facts(view))
        hidden = site.render(False)["facts"]["inferred_constraints"]
        self.assertNotIn("values", hidden)
        self.assertNotIn("interval", hidden)
        self.assertNotIn("inferred_constraints", STANDARD)
