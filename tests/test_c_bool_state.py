"""Inspect source only. No C examples are built or run."""
import unittest
from unittest.mock import patch

from jstring import Inspector
from jstring.predicates import c_bool_context
from jstring.review import review
from jstring.scalar import scalar


def condition(body, prefix="", ext="c", facts="state,value"):
    file = "paint." + ext
    source = prefix + "\nint paint(bool input){" + body + " if(flag) return 7; return 3;}"
    tool = Inspector({file: source})
    if error := tool.evaluator.source_error(file):
        raise AssertionError(error)
    start = source.rindex("flag")
    return tool.at(file, start, start + 4, facts=facts)["facts"]


class CBoolStateTests(unittest.TestCase):
    def test_locals_copy_and_last_write(self):
        for body, expected in [
            ("bool flag=true;", True),
            ("bool first=false; bool flag=first;", False),
            ("bool flag=false; flag=true;", True),
            ("bool flag=true; flag=false;", False),
            ("bool flag; flag=false;", False),
            ("bool flag=input; flag=true;", True),
        ]:
            with self.subTest(body=body):
                for result in condition(body).values():
                    self.assertTrue(result["complete"], result)
                    self.assertEqual(result["kind"], "boolean")
                    self.assertIs(result["value"], expected)

    def test_uncertain_types_and_conversions_do_not_prove_a_constant(self):
        for prefix, decl, rhs in [
            ("#define bool int", "bool", "true"),
            ("#define true false", "bool", "true"),
            ("#define false true", "bool", "false"),
            ("#define _Bool int", "_Bool", "true"),
            ('#include "palette.h"', "bool", "true"),
            ("typedef int bool;", "bool", "true"),
            ("typedef int (*bool)(void);", "bool", "true"),
            ("typedef bool Flag;", "Flag", "true"),
            ("typedef int boolean;", "boolean", "true"),
            ("enum {true=0, false=1};", "bool", "true"),
            ("", "volatile bool", "true"),
            ("", "static bool", "true"),
            *(("", "bool", rhs) for rhs in ("input", "read()", "0", "1", "2<3", "(bool)1")),
        ]:
            for body in (f"{decl} flag={rhs};", f"{decl} flag=false; flag={rhs};"):
                with self.subTest(prefix=prefix, body=body):
                    for result in condition(body, prefix).values():
                        self.assertFalse(result["complete"], result)
                        self.assertNotIn("value", result)

    def test_existing_types_and_unrelated_names(self):
        for decl, prefix, ext in [
            ("_Bool", "#define bool int", "c"),
            ("bool", "#include <vector>", "cpp"),
            ("bool", "typedef int Color; /* #define bool int */", "c"),
        ]:
            with self.subTest(decl=decl, prefix=prefix, ext=ext):
                state = condition(f"{decl} flag=false; flag=true;", prefix, ext)["state"]
                self.assertIs(state["value"], True)
                value = condition(f"const {decl} flag=true;", prefix, ext, "value")["value"]
                self.assertIs(value["value"], True)

    def test_shadowed_literal_cannot_drive_a_branch_or_a_bool_copy(self):
        for prefix, literal in [
            ("#define true 0", "true"), ("#define false 1", "false"),
            ("enum {true=0, false=1};", "true"), ("int false=1;", "false"),
            ('#include "palette.h"', "true"),
        ]:
            with self.subTest(prefix=prefix):
                for body in (f"_Bool flag={literal};", f"_Bool flag; flag={literal};"):
                    for fact in condition(body, prefix).values():
                        self.assertFalse(fact["complete"], fact)
                for guard in (literal, f"flag=={literal}"):
                    source = prefix + f"\nint paint(void){{_Bool flag=false; if({guard}) return 7; return 3;}}"
                    tool = Inspector({"paint.c": source})
                    start = source.rindex(literal)
                    end = start + len(literal)
                    node = tool.evaluator.exact_node("paint.c", start, end)
                    self.assertFalse(scalar(node, "c")["complete"])
                    facts = tool.at("paint.c", start, end, facts="value,state,interproc,types")["facts"]
                    for fact in facts.values():
                        self.assertFalse(fact["complete"], fact)
                    unit = tool.at("paint.c", source.index("int paint"), len(source), facts="state")
                    self.assertEqual(unit["facts"]["state"]["value"], [3, 7])

    def test_enum_shadowing_is_local(self):
        for decl in ("bool flag=true;", "bool flag=false; flag=true;"):
            for name, expected in [("flag", [3, 7]), ("color", 7)]:
                with self.subTest(decl=decl, name=name):
                    src = f"int paint(void){{{decl} {{enum {{{name}=0}}; if(flag) return 7;}} return 3;}}"
                    tool = Inspector({"paint.c": src})
                    start = src.rindex("flag")
                    for fact in tool.at("paint.c", start, start + 4, facts="state,value")["facts"].values():
                        self.assertEqual(fact["complete"], name != "flag", fact)
                    state = tool.at("paint.c", 0, len(src), facts="state")["facts"]["state"]
                    self.assertEqual(state["value"], expected)

    def test_context_is_lazy_shared_and_snapshot_local(self):
        src = ("int size(void){int width=4; return width;}\n"
               "int paint(void){bool flag=true; return flag;}\n"
               "int show(void){bool other=false; return other;}\n")
        tool = Inspector({"paint.c": src})

        def query(tool, source, token, facts):
            start = source.rindex(token)
            return tool.at("paint.c", start, start + len(token), facts=facts)["facts"][facts]

        with patch("jstring.predicates.c_bool_context", wraps=c_bool_context) as scan:
            self.assertEqual(query(tool, src, "width", "value")["value"], 4)
            scan.assert_not_called()
            self.assertIs(query(tool, src, "flag", "value")["value"], True)
            self.assertIsNone(tool._dataflow)
            self.assertIs(query(tool, src, "other", "state")["value"], False)
            scan.assert_called_once()
            edited = "#define true false\n" + src
            fresh = tool.updated({"paint.c": edited})
            for key in ("state", "value"):
                self.assertFalse(query(fresh, edited, "flag", key)["complete"])
            self.assertIs(query(tool, src, "flag", "state")["value"], True)
            self.assertEqual(scan.call_count, 2)

    def test_context_budget_fails_closed(self):
        facts = condition("bool flag=true;", "/* pad */\n" * 32_768)
        for result in facts.values():
            self.assertFalse(result["complete"])

    def test_review_rechecks_changed_context_only(self):
        base = (b"int setup(void){return 0;}\n"
                b"int paint(void){bool flag=false; flag=true; if(flag) return 7; return 3;}\n"
                b"int size(void){int width=4; return width;}\n")
        for edit, expected in [(b"\n#define bool int\n", [3, 7]), (b"typedef int bool;", [3, 7]),
                               (b"int padding=2;", 7)]:
            modified = base.replace(b"return 0;", edit + b"return 0;")
            for old, new in [(base, modified), (modified, base)]:
                with self.subTest(edit=edit, forward=old == base):
                    stats = {}
                    args = {"paint.c": old}, {"paint.c": new}
                    report = review(*args, facts="state,constraints", include_values=True, stats=stats)
                    with patch("jstring.review_reuse.reuse", return_value=None):
                        fresh = review(*args, facts="state,constraints", include_values=True)
                    self.assertEqual(report, fresh)
                    self.assertEqual(stats["reused"], 2 if expected == 7 else 1)
                    side = "after" if old == base else "before"
                    self.assertEqual(report["items"][1][side]["facts"]["state"]["value"], expected)

    def test_review_rechecks_literal_even_without_a_bool_declaration(self):
        base = (b"int setup(void){\n/* padding  */\nreturn 0;}\n"
                b"int paint(void){if(true) return 7; return 3;}\n"
                b"int shape(void){if(false) return 5; return 1;}\n"
                b"int show(void){return paint();}\n"
                b"int size(void){return 4;}\n")
        modified = base.replace(b"/* padding  */", b"#define true 0")
        for old, new in [(base, modified), (modified, base)]:
            for facts in ("state,constraints", "interproc", "parameters"):
                with self.subTest(facts=facts, forward=old == base):
                    args = {"paint.c": old}, {"paint.c": new}
                    stats = {}
                    report = review(*args, facts=facts, include_values=True, stats=stats)
                    with patch("jstring.review_reuse.reuse", return_value=None):
                        fresh = review(*args, facts=facts, include_values=True)
                    self.assertEqual(report, fresh)
                    self.assertEqual(stats["reused"], 2)
