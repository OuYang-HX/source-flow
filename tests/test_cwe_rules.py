"""Opt-in syntax checks on isolated Java fixtures. No Java compilation or execution."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


AST_GREP = os.environ.get("AST_GREP")
RULES = Path(__file__).resolve().parents[1] / "evaluation" / "cwe" / "rules"


@unittest.skipUnless(AST_GREP, "set AST_GREP to the ast-grep 0.51.4 executable")
class FixtureRuleTests(unittest.TestCase):
    def check_sites(self, body, kept, removed=()):
        executable = os.path.abspath(AST_GREP) if os.path.dirname(AST_GREP) else AST_GREP
        source = (
            "class Fixture0000 { int field; "
            "void example(int x, int y, String s, int[] a, Integer n) {\n"
            + body + "\n} }"
        ).encode("utf-8")
        with tempfile.TemporaryDirectory() as directory:
            fixture = Path(directory) / "Fixture0000.java"
            fixture.write_bytes(source)
            for name, expected in (("basic", [*kept, *removed]), ("guarded", kept)):
                with self.subTest(rule=name):
                    rules = (RULES / f"{name}.yml").read_text(encoding="utf-8")
                    result = subprocess.run(
                        [executable, "scan", "--inline-rules", rules, "--json=stream", fixture.name],
                        cwd=directory, capture_output=True, text=True, timeout=15,
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)
                    sites = []
                    for line in result.stdout.splitlines():
                        hit = json.loads(line)
                        self.assertEqual(hit["severity"], "info")
                        variable = hit["metaVariables"]["single"]["V"]
                        span = variable["range"]["byteOffset"]
                        self.assertEqual(source[span["start"]:span["end"]], variable["text"].encode())
                        sites.append((hit["ruleId"], hit["text"], variable["text"]))
                    self.assertCountEqual(sites, expected)

    def test_identifier_sites_and_multiple_hits(self):
        self.check_sites("""
            IO.writeLine(100 / x + x % y + s.length() + a.length + n.toString());
            IO.writeLine(9 / (x + y) + 1.5 / x + 4 % 3 + s.trim().length());
        """, kept=[
            ("juliet-369", "100 / x", "x"), ("juliet-369", "x % y", "y"),
            ("juliet-476", "s.length()", "s"), ("juliet-476", "a.length", "a"),
            ("juliet-476", "n.toString()", "n"),
        ])

    def test_single_print_in_positive_branch(self):
        self.check_sites(r"""
            int z = x;
            if (y > 0) {
                if (z != 0) { IO.writeLine("100/" + z + " = " + (100 / z) + "\n"); }
                else { IO.writeLine(101 / z); }
            }
            if (0 != x) IO.writeLine(8 % x + 9 / y);
            if (s != null) { IO.writeLine("" + s.length()); } else IO.writeLine(s.toString());
            if (null != n) IO.writeLine(n.toString());
            if (a != null) { IO.writeLine("" + a.length); }
        """, kept=[
            ("juliet-369", "101 / z", "z"), ("juliet-369", "9 / y", "y"),
            ("juliet-476", "s.toString()", "s"),
        ], removed=[
            ("juliet-369", "100 / z", "z"), ("juliet-369", "8 % x", "x"),
            ("juliet-476", "s.length()", "s"), ("juliet-476", "n.toString()", "n"),
            ("juliet-476", "a.length", "a"),
        ])

    def test_unrelated_checks_writes_and_compound_conditions_are_retained(self):
        self.check_sites("""
            if (y != 0) { IO.writeLine(1 / x); }
            if (x == 0) IO.writeLine(2 / x);
            if (field != 0) IO.writeLine(3 / field);
            if (x != 0) { x = 0; IO.writeLine(4 % x); }
            if (x != 0) IO.writeLine(x-- + 5 / x);
            if (s != null) { s = null; IO.writeLine(s.length()); }
            if (n != null) IO.writeLine("" + (n = null) + n.toString());
            if (s != null && s.length() > 0) IO.writeLine(s.length());
            if (s != null & s.length() > 0) IO.writeLine(1);
        """, kept=[
            ("juliet-369", "1 / x", "x"), ("juliet-369", "2 / x", "x"),
            ("juliet-369", "3 / field", "field"), ("juliet-369", "4 % x", "x"),
            ("juliet-369", "5 / x", "x"), ("juliet-476", "n.toString()", "n"),
            *[("juliet-476", "s.length()", "s")] * 4,
        ])
