"""Java integral casts evaluate their operands before converting the result."""
import unittest

from jstring import Inspector
from tests.test_dataflow import span


def inspect(body, *tokens):
    src = f"class View {{ static void draw(int size) {{ {body} }} }}"
    rows = Inspector({"View.java": src}).at_many(
        "View.java", [span(src, token) for token in tokens], facts="state,constraints")
    return [row["facts"] for row in rows]


class JavaCastReadTests(unittest.TestCase):
    def exact(self, facts, value):
        self.assertTrue(facts["state"]["complete"], facts)
        self.assertEqual(facts["state"]["value"], value)
        self.assertTrue(facts["constraints"]["complete"], facts)
        self.assertEqual(facts["constraints"]["interval"], {"lower": value, "upper": value})

    def unknown(self, facts):
        self.assertFalse(facts["state"]["complete"], facts)
        self.assertNotIn("value", facts["state"])

    def test_assigned_operand_and_checked_int_result(self):
        body = "int x; x=2; int r=(int)(x+1); IO.writeLine(r);"
        result, read, sum_, cast = inspect(body, "r", "x", "x+1", "(int)(x+1)")
        self.exact(read, 2)
        for item in (sum_, cast, result):
            self.exact(item, 3)

    def test_operand_before_conversion_and_unknown_consumer(self):
        for target in ("byte", "short", "char", "long"):
            with self.subTest(target=target):
                expr = f"({target})x"
                read, cast = inspect(f"int x=65537; IO.writeLine({expr});", "x", expr)
                self.exact(read, 65537)
                self.unknown(cast)
                self.assertNotIn("interval", cast["constraints"])

    def test_guard_refines_only_the_operand_of_a_narrowing_cast(self):
        body = "if(size<127 || size>130)return; IO.writeLine((byte)size);"
        read, cast = inspect(body, "size", "(byte)size")
        self.unknown(read)
        self.assertEqual(read["constraints"]["interval"], {"lower": 127, "upper": 130})
        self.unknown(cast)
        self.assertNotIn("interval", cast["constraints"])

    def test_no_unchecked_conversion_or_overflow(self):
        read, cast = inspect("int x=2147483647; IO.writeLine((int)(x+1));", "x", "(int)(x+1)")
        self.exact(read, 2147483647)
        self.unknown(cast)
        for before in ("long x=4294967297L;", "double x=2.5;", "var x=(byte)127; x++;",
                       "int x=2147483647; ++x;"):
            with self.subTest(before=before):
                cast, = inspect(before + " IO.writeLine((int)x);", "(int)x")
                self.unknown(cast)

    def test_unresolved_call_inside_cast_invalidates_heap_contents(self):
        body = "int[] a={3}; int r=(int)adjust(a); IO.writeLine(a[0]);"
        call, cast, after = inspect(body, "adjust(a)", "(int)adjust(a)", "a[0]")
        for item in (call, cast, after):
            self.unknown(item)
        self.assertIn("unresolved direct call", call["state"]["reasons"])

    def test_updates_keep_write_semantics_and_nested_writes_remain_unsupported(self):
        for update, stored in (("++x", 3), ("x++", 3), ("--x", 1), ("x--", 1)):
            with self.subTest(update=update):
                # A standalone target reports the value stored, including for postfix.
                target, = inspect(f"int x=2; {update};", "x")
                self.exact(target, stored)
                # The IR rejects nested writes before expression evaluation.
                read, cast = inspect(f"int x=2; IO.writeLine((int)({update}));", "x", f"(int)({update})")
                self.unknown(read)
                self.unknown(cast)
