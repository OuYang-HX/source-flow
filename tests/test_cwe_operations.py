"""Small arithmetic fixtures. No Java compilation, corpus or network required."""
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

from evaluation.cwe.operations import RULE_IDS, disposition
from jstring import Inspector


FILE = "Example.java"
RULES = Path(__file__).resolve().parents[1] / "evaluation" / "cwe" / "rules" / "operations.yml"
AST_GREP = os.environ.get("AST_GREP")


def point(value):
    return {"state": {"complete": True, "kind": "integer", "value": value}}


def interval(lo, hi):
    return {"constraints": {"complete": True, "kind": "integer",
                            "interval": {"lower": lo, "upper": hi}}}


def decide(rule, body, facts=None):
    source = ("class Example { void run() { /* 例 */ " + body + " } }").encode()
    pos = source.index(b"@")
    view = Inspector({FILE: source.replace(b"@", b"")})
    node = view.evaluator.exact_node(FILE, pos, pos + 1)
    if facts is None:
        row, = view.at_many(FILE, [(pos, pos + 1)], facts="state,constraints")
        facts = row["facts"]
    return disposition(rule, node, facts)


class OperationTests(unittest.TestCase):
    def test_exact_operand_and_update_facts_from_inspector(self):
        self.assertEqual(decide("op-add", "int x=2; int y=@x+1;"), "drop:fits-result")
        self.assertEqual(decide("op-increment", "int x=2; @x++;"), "drop:no-wrap")
        self.assertEqual(decide("op-decrement", "int x=2; --@x;"), "drop:no-wrap")
        self.assertEqual(decide("op-index", "int x=2; int[] t=new int[3]; t[@x]=42;"),
                         "drop:in-bounds")
        self.assertTrue(decide("op-add", "int x=2147483647; int y=@x+1;").startswith("keep:"))

    def test_written_values_at_update_endpoints(self):
        for rule, token, wrapped, interior in (("op-increment", "++", -128, 127),
                                                ("op-decrement", "--", 127, -128)):
            source = f"class Example {{ void run() {{ byte x=2; x{token}; }} }}".encode()
            start = source.rindex(b"x")
            view = Inspector({FILE: source})
            node = view.evaluator.exact_node(FILE, start, start + 1)
            for value, expected in ((wrapped, "keep:possible-wrap"), (interior, "drop:no-wrap")):
                facts = point(value)
                facts["state"]["evidence"] = [
                    {"role": "definition", "byteOffset": {"start": start, "end": start + 4}},
                ]
                self.assertEqual(disposition(rule, node, facts), expected)

    def test_signed_widths_and_promotion(self):
        for typ, bits in (("byte", 8), ("short", 16), ("int", 32), ("long", 64)):
            limit = 1 << (bits - 1)
            for name, expr, inner, edge in (
                    ("op-add", "@x+1", limit - 2, limit - 1),
                    ("op-subtract", "@x-1", -limit + 1, -limit),
                    ("op-multiply", "@x*2", limit // 2 - 1, limit // 2),
                    ("op-multiply-low", "@x*2", -limit // 2, -limit // 2 - 1)):
                body = f"{typ} x=0; {typ} z=({typ})({expr});"
                with self.subTest(typ=typ, op=name):
                    self.assertEqual(decide(name, body, point(inner)), "drop:fits-result")
                    self.assertEqual(decide(name, body, point(edge)), "keep:result-range")
        self.assertEqual(decide("op-add", "byte x=0; int y=@x+1;", point(127)), "drop:fits-result")
        self.assertEqual(decide("op-add", "int x=0; long y=(long)(@x+1);", point(2**31 - 1)),
                         "keep:result-range")
        self.assertEqual(decide("op-add", "int x=0; long y=@x+1L;", point(2**31 - 1)),
                         "drop:fits-result")

    def test_square_and_cast_include_all_candidates(self):
        square = "int x=0; int y=x*@x;"
        self.assertEqual(decide("op-square", square, interval(-46340, 46340)), "drop:fits-result")
        self.assertEqual(decide("op-square", square, interval(-46341, 3)), "keep:result-range")
        for typ, limit in (("byte", 128), ("short", 32768), ("int", 2**31)):
            body = f"long x=2; {typ} y=({typ})(@x);"
            for values, expected in (([-limit, limit - 1], "drop:fits-cast"),
                                     ([-limit - 1, 1], "keep:cast-range"),
                                     ([0, limit], "keep:cast-range")):
                fact = {"state": {"complete": True, "kind": "finite",
                                  "elementKind": "integer", "value": values}}
                self.assertEqual(decide("op-narrow", body, fact), expected)

    def test_retain_missing_malformed_or_mismatched_inputs(self):
        body = "int x=2; int y=@x+1;"
        self.assertEqual(decide("op-add", body, interval(None, 8)), "drop:fits-result")
        for facts in ({}, point(True), point(1.0), point(2**31), interval(1, -2),
                      interval(None, None), interval(False, 5), interval(1, None),
                      {"state": {"complete": False, "kind": "integer", "value": 1}},
                      {"state": {"complete": True, "kind": "finite",
                                 "elementKind": "integer", "value": []}}):
            self.assertTrue(decide("op-add", body, facts).startswith("keep:"))
        for rule, bad in (
                ("op-add", "double x=2; double y=@x+1;"),
                ("op-add", "int x=2; int y=1+@x;"),
                ("op-subtract", body),
                ("op-square", "int x=2, y=2; int z=@x*y;"),
                ("op-multiply", "int x=2; int y=@x*3;"),
                ("op-narrow", "byte x=2; short y=(short)@x;"),
                ("op-narrow", "int x=2; byte y=(byte)(@x+1);"),
                ("op-increment", "int x=2; @x++;"),
                ("op-decrement", "int x=2; int z=--@x;")):
            with self.subTest(rule=rule, body=bad):
                self.assertTrue(decide(rule, bad, point(2)).startswith("keep:"))
        with self.assertRaises(ValueError):
            decide("op-other", body, point(2))

    def test_index_needs_both_bounds_and_stable_extent(self):
        for declaration in ("int[] a=new int[3];", "int a[]={1,2,3};",
                            "int[] a=new int[]{1,2,3};"):
            body = "int i=1; " + declaration + " int x=a[@i];"
            with self.subTest(declaration=declaration):
                self.assertEqual(decide("op-index", body, interval(0, 2)), "drop:in-bounds")
                for facts in (point(-1), point(3), interval(None, 2), interval(0, None)):
                    self.assertEqual(decide("op-index", body, facts), "keep:index-range")
        for declaration in ("int[] a=new int[i];", "int[] a=new int[5]; a=new int[1];",
                            "int[][] a=new int[3][3];", "int[] a=other();"):
            body = "int i=1; " + declaration + " use(a[@i]);"
            self.assertTrue(decide("op-index", body, point(1)).startswith("keep:"))

    def test_positive_size_only_for_first_element_exercise(self):
        body = "int n=2; int a[]=null; if(n>=0) { a=new int[@n]; a[0]=5; }"
        self.assertEqual(RULE_IDS["op-size"], 129)
        for facts in (point(1), interval(1, None), interval(2, 100)):
            self.assertEqual(decide("op-size", body, facts), "drop:positive-length")
        for facts in (point(0), point(-1), interval(0, None), interval(None, 2), {}):
            self.assertTrue(decide("op-size", body, facts).startswith("keep:"))
        for other in ("short n=2; use(new int[@n]);", "int n=2; use(new long[@n]);",
                      "int n=2; use(new int[@n][2]);", "int n=2; use(new int[@n-2]);"):
            self.assertTrue(decide("op-size", other, point(2)).startswith("keep:"))

    def test_size_rejects_extra_dimensions_and_initializer_elements(self):
        for expr in ("new int[@n][]", "new int[2][@n]", "new int[]{@n}", "new int[][]{{@n}}"):
            with self.subTest(expr=expr):
                self.assertEqual(decide("op-size", f"int n=2; use({expr});", point(2)),
                                 "keep:array-shape")

    def test_floating_operations_never_apply_integer_filter(self):
        self.assertEqual(RULE_IDS["op-floating"], 369)
        for token in ("/", "%"):
            body = f"int x=2; double y=100.0 {token} @x;"
            for facts in (point(2), point(0), interval(1, None), {}):
                self.assertEqual(decide("op-floating", body, facts), "keep:floating")


@unittest.skipUnless(AST_GREP, "set AST_GREP to the ast-grep 0.51.4 executable")
class OperationRuleTests(unittest.TestCase):
    def test_inline_rules_match_only_exact_identifier_operands(self):
        source = """class Example {
            void run(int x, int y, int[] a) {
                /* 例 */ int b = (int)(x + 1), c = x - 1, d = x * 2, e = x * x;
                ++x; y++; --x; y--;
                use((byte)x, (short)(y), a[x]); a[y] = 42;
                use(x*y, x*3, x+12, 2-x, x+1.0, new int[x], a[x+3], (byte)obj.x);
                use(100.0 / x, 100.0 % y, 100 / x, 1.5 / y, new int[x][2], new long[y]);
                use(new int[x][], new int[2][x], new int[]{x}, new int[][]{{x}});
            }
        }""".encode()
        executable = os.path.abspath(AST_GREP) if os.path.dirname(AST_GREP) else AST_GREP
        with TemporaryDirectory() as directory:
            (Path(directory) / FILE).write_bytes(source)
            scan = subprocess.run([executable, "scan", "--inline-rules", RULES.read_text("utf-8"),
                                   "--json=stream", FILE], cwd=directory, capture_output=True, timeout=15)
        self.assertEqual(scan.returncode, 0, scan.stderr)
        found = []
        for line in scan.stdout.splitlines():
            hit = json.loads(line)
            self.assertEqual((hit["severity"], hit["language"]), ("info", "Java"))
            operand = hit["metaVariables"]["single"]["V"]
            span = operand["range"]["byteOffset"]
            self.assertEqual(source[span["start"]:span["end"]], operand["text"].encode())
            found.append((hit["ruleId"], operand["text"]))
        self.assertEqual(set(RULE_IDS), {name for name, _ in found})
        self.assertCountEqual(found, [
            ("op-add", "x"), ("op-subtract", "x"), ("op-square", "x"),
            ("op-multiply", "x"), ("op-multiply-low", "x"),
            ("op-increment", "x"), ("op-increment", "y"),
            ("op-decrement", "x"), ("op-decrement", "y"),
            ("op-narrow", "x"), ("op-narrow", "y"), ("op-index", "x"), ("op-index", "y"),
            ("op-size", "x"), ("op-floating", "x"), ("op-floating", "y"),
        ])
