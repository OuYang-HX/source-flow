"""Source-only order proofs on elementary Java functions."""
import json
import unittest
from unittest.mock import patch

from jstring import Inspector


def _query(body, expr, params="int x, int y, int z"):
    source = f"class T {{ boolean f({params}) {{ {body} }} }}".encode()
    start = source.rindex(expr.encode())
    return Inspector({"T.java": source}).at(
        "T.java", start, start + len(expr.encode()), facts="relations")["facts"]["relations"]


class RelationTests(unittest.TestCase):
    def known(self, result, value):
        self.assertTrue(result["complete"], result)
        self.assertIs(result["mayReach"], True)
        self.assertIs(result["value"], value)
        self.assertEqual(result["reasons"], [])
        self.assertTrue(result["evidence"])
        self.assertTrue(all(e["role"] and e["line"] > 0 for e in result["evidence"]))

    def unknown(self, result):
        self.assertFalse(result["complete"], result)
        self.assertTrue(result["reasons"])
        self.assertIsNone(result["mayReach"])
        self.assertIsNone(result["value"])
        self.assertEqual(result["evidence"], [])

    def test_order_equality_and_guard_continuations(self):
        for guard, expr, expected in [
            ("if (x < y) return false;", "y <= x", True),
            ("if (!(x < y)) return false;", "y <= x", False),
            ("if (x > y || y >= z) return false;", "x < z", True),
            ("if (x > y || y > x) return false;", "x != y", False),
            ("if (x == y) return false; if (x > y) return false;", "x < y", True),
            ("if (x < y && y <= z) {} else return false;", "z <= x", False),
        ]:
            with self.subTest(guard=guard):
                self.known(_query(f"{guard} return {expr};", expr), expected)
        self.unknown(_query("if (x < y) return false; return x == y;", "x == y"))

    def test_exclusion_is_distinct_from_a_false_value(self):
        body = "if (x < y) {\n if (y <= x) return z < y;\n} return false;"
        self.known(_query(body, "y <= x"), False)
        result = _query(body, "z < y")
        self.assertTrue(result["complete"])
        self.assertIs(result["mayReach"], False)
        self.assertIsNone(result["value"])
        self.assertEqual(len(result["selectedBlocks"]), 1)
        self.assertEqual([r["line"] for r in result["evidence"] if r["role"] == "guard"], [1, 2])
        self.unknown(_query("return false; return x == y;", "x == y"))

    def test_short_circuit_context_and_skipped_subexpressions(self):
        for op, outcome in (("&&", False), ("||", True)):
            expr = f"x < y {op} (y <= x)"
            self.known(_query(f"return {expr};", expr), outcome)
            self.known(_query(f"return {expr};", "y <= x"), outcome)
        self.unknown(_query("return x == x || y < y;", "y < y"))
        self.unknown(_query("return x < y || y < x;", "x < y || y < x"))

    def test_storage_extrema_and_mixed_integral_promotion(self):
        for params, expr, expected in [
            ("byte x", "x < 128", True),
            ("short x", "x < -32768", False),
            ("int x", "x > 2_147_483_647L", False),
            ("int x", "-2147483648 <= x", True),
            ("long x", "x <= 9223372036854775807L", True),
            ("long x", "-9223372036854775808L > x", False),
        ]:
            with self.subTest(expr=expr):
                self.known(_query(f"return {expr};", expr, params), expected)
        body = "if (x >= y || y > z) return false; return x < z;"
        self.known(_query(body, "x < z", "byte x, int y, long z"), True)
        self.unknown(_query("return x <= 2147483647;", "x <= 2147483647", "long x"))

    def test_direct_copies_and_projection_after_kill(self):
        self.known(_query("long v=x, w=v; return w==x;", "w==x"), True)
        self.known(_query("if (x >= y) return false; x=y; return x<y;", "x<y"), False)
        self.known(_query("if (x >= y || y >= z) return false; ++y; return x<z;", "x<z"), True)
        self.known(_query("int t=x; if (x>=y) return false; x++; return t<y;", "t<y"), True)
        self.known(_query("int t; t=-1; if (x<=t) return false; return x>=0;", "x>=0"), True)
        self.known(_query("{int v=1;} {int v=2; return v==2;}", "v==2"), True)
        for update in ("y++;", "x+=z;", "x=z;", "y=x-1;", "x=(byte)x;"):
            with self.subTest(update=update):
                self.unknown(_query(f"if (x>=y) return false; {update} return x<y;", "x<y"))

    def test_join_requires_agreement_on_every_path(self):
        self.known(_query("if (x<y) x=y; else y=x; return x==y;", "x==y"), True)
        prefix = "if (x>=y) return false; if (z>0) x=y;"
        self.known(_query(prefix + "return x<=y;", "x<=y"), True)
        self.unknown(_query(prefix + "return x<y;", "x<y"))

    def test_unproven_primitive_and_machine_arithmetic_assumptions(self):
        for params, prefix, expr in [
            ("int x", "", "x+1>x"),
            ("long x", "", "x-1<x"),
            ("int x", "byte v=(byte)x;", "v==x"),
            ("int x", "var v=x;", "v==x"),
            ("double x, double y", "if (x<y) return false;", "y<=x"),
            ("float x", "", "x==x"),
            ("Integer x, Integer y", "if (x>=y) return false;", "x<y"),
            ("int a[], int b[]", "if (a==b) return false;", "a!=b"),
            ("int[] a, int[] b, int x", "if (a[0]>=x) return false; b[0]=x;", "a[0]<x"),
        ]:
            with self.subTest(params=params, expr=expr):
                self.unknown(_query(f"{prefix} return {expr};", expr, params))
        for file, src in [
            ("m.py", "def f(x: int, y: int):\n    if x<y:\n        return y<=x\n"),
            ("m.cpp", "bool f(int& x,int& y){if(x<y) return y<=x;return false;}"),
        ]:
            i = src.index("y<=x")
            self.unknown(Inspector({file: src}).at(file, i, i+4, facts="relations")["facts"]["relations"])

    def test_unfinished_bindings_and_unmodeled_control(self):
        for body in (
            "int t; return t==t;",
            "int t; if (x>0) t=x; return t==t;",
            "int t=t; return t==t;",
            "int t=x; while (x>y) { --x; } return t==t;",
            "int t=x; try {++x;} finally {++y;} return t==t;",
            "int t=x; if (++x>y) return false; return t==t;",
        ):
            with self.subTest(body=body):
                self.unknown(_query(body, "t==t"))
        # The source reader rejects Unicode escapes before dispatching facts.
        blocked = _query(r"int t=x; /* \u0041 */ return t==t;", "t==t")
        self.assertFalse(blocked["complete"])
        self.assertIn("unsupported Java Unicode escape", blocked["reasons"])

    def test_budget_exhaustion_drops_partial_answers(self):
        body = "if (!(x!=y)) return false; return x!=y;"
        for limit, cap in [("_MAX_SLOTS", 1), ("_MAX_PATHS", 1), ("_MAX_CELLS", 0),
                           ("_MAX_EVIDENCE", 1), ("_MAX_DEPTH", 0)]:
            with self.subTest(limit=limit), patch("jstring.relations." + limit, cap):
                result = _query(body, "x!=y")
                self.unknown(result)
                self.assertIn("limit exceeded", str(result["reasons"]))

    def test_opt_in_snapshot_isolation_and_source_free_evidence(self):
        src = "class T {boolean f(int 昨日, int 今日){if (昨日>=今日) return false; return 昨日<今日;}}".encode()
        expr = "昨日<今日".encode()
        i = src.index(expr)
        view = Inspector({"T.java": src})
        self.assertNotIn("relations", view.at("T.java", i, i+len(expr))["facts"])
        unit, = view._unit.units.values()
        self.assertNotIn("relations", vars(unit))

        def read(snapshot):
            return snapshot.at("T.java", i, i+len(expr), facts="relations")["facts"]["relations"]

        answer = read(view)
        self.known(answer, True)
        self.assertNotIn("昨日", json.dumps(answer, ensure_ascii=False))
        answer["evidence"][0]["line"] = -1
        self.known(read(view), True)
        self.known(read(view.updated({"T.java": src.replace(b">=", b"<=")})), False)
        self.known(read(view), True)


if __name__ == "__main__":
    unittest.main()
