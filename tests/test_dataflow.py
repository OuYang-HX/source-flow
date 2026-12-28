"""Source-only transfer, branch, budget and isolation checks on layout calculations."""
from __future__ import annotations

import itertools
import json
import unittest
from unittest.mock import patch

from jstring import Inspector
from jstring.domain import INT, UNKNOWN, Limit, binary, interval, join, literal, narrow


def span(src, token):
    raw = token.encode()
    start = src.encode().rindex(raw)
    return start, start + len(raw)


def facts(file, src, token, names="state,constraints", **deps):
    return Inspector({file: src, **deps}).at(file, *span(src, token), facts=names)["facts"]


def java(body, token="width", *, params="boolean compact, int size", helpers="", names="state,constraints"):
    src = f"class View {{ {helpers} static int draw({params}) {{ {body} }} }}"
    return facts("View.java", src, token, names)


class DataFlowTests(unittest.TestCase):
    def exact(self, state, expected):
        self.assertTrue(state["complete"], state)
        self.assertEqual(type(state["value"]), type(expected))
        self.assertEqual(state["value"], expected)
        json.dumps(state, allow_nan=False)

    def unknown(self, state):
        self.assertFalse(state["complete"])
        self.assertTrue(state["reasons"])
        self.assertNotIn("value", state)

    def test_scalar_reassignment_across_grammars(self):
        for ext, src in [
            ("java", "class Panel {int draw(){int width=2; width=4; return width;}}"),
            ("py", "def draw():\n    width=2\n    width=4\n    return width"),
            ("js", "function draw(){let width=2; width=4; return width;}"),
            ("ts", "function draw():number{let width:number=2; width=4; return width;}"),
            ("ets", "function draw():number{let width:number=2; width=4; return width;}"),
            ("tsx", "function draw():number{let width:number=2; width=4; return width;}"),
            ("go", "package p\nfunc draw()int{width:=2; width=4; return width}"),
            ("c", "int draw(void){int width=2; width=4; return width;}"),
            ("cpp", "int draw(){int width=2; width=4; return width;}"),
            ("rs", "fn draw()->i32{let mut width=2; width=4; width}"),
            ("sql", "SELECT 2+2 AS width;"),
        ]:
            with self.subTest(ext=ext):
                item = facts("view." + ext, src, "2+2" if ext == "sql" else "width")
                self.exact(item["state"], 4)
                self.assertEqual(item["constraints"]["interval"], {"lower": 4, "upper": 4})

    def test_old_copy_and_rhs_before_write(self):
        src = """class Panel {int show(){
            int width=3, saved=width;
            width=width+4;
            return saved;
        }}"""
        inspector = Inspector({"View.java": src})
        for expression, expected in (("saved", 3), ("width", 3), ("width+4", 7)):
            item = inspector.at("View.java", *span(src, expression), facts="state")["facts"]["state"]
            self.exact(item, expected)
        original = java("int width=3; int saved=width; width=4; return saved;", "saved")
        self.assertEqual([e["role"] for e in original["state"]["evidence"]].count("definition"), 2)

    def test_nested_shadowing_and_string_updates(self):
        item = facts("view.js", "function view(){let width=3; {let width=5;width+=1;}return width;}", "width")
        self.exact(item["state"], 3)
        item = facts("v.py", 'def view():\n    title="A"\n    title+="B"\n    return title', "title")
        self.exact(item["state"], "AB")

    def test_bounded_updates(self):
        for op, expected in [("width++", 7), ("--width", 5), ("width+=2", 8), ("width*=3", 18),
                             ("width-=4", 2), ("width/=3", 2), ("width%=5", 1)]:
            with self.subTest(op=op):
                self.exact(java(f"int width=6; {op}; return width;")["state"], expected)

    def test_join_and_missing_assignment(self):
        for before, otherwise, expected in [("int width;", "else width=3;", 3),
                                              ("int width=4;", "", [3, 4]),
                                              ("int width;", "", None)]:
            result = java(before + " if(compact) width=3; " + otherwise + " return width;")["state"]
            if expected is None:
                self.unknown(result)
            else:
                self.exact(result, expected)
        self.exact(java("int width=0; if(false)width=3;return width;")["state"], 0)
        self.unknown(java("if (true) return 3; int width=7; return width;")["state"])

    def test_conservative_choices_and_path_refinement(self):
        self.exact(java("int width=compact?2:5;return width*2;", "width*2")["state"], [4, 10])
        self.exact(java("if(size!=4)return 0;return size+1;", "size+1")["state"], 5)
        self.exact(java("if(size<=2)return 0; if(size<4)return size;return 0;", "size")["state"], 3)
        self.exact(java("if(compact){if(!compact)return 0;return compact?5:4;}return 0;",
                        "compact?5:4")["state"], 5)

    def test_bounds_both_directions_and_short_circuit(self):
        for guard in ["size<1 || size>8", "1>size || 8<size", "!(size>=1 && size<9)"]:
            with self.subTest(guard=guard):
                data = java("if (" + guard + ") return 0; return size+2;", "size+2")
                self.assertEqual(data["constraints"]["interval"], {"lower": 3, "upper": 10})
                self.unknown(data["state"])
        union = java("if (size<1 || size>8) return size; return 0;", "size")["constraints"]
        self.assertNotIn("interval", union)
        yes = java("if (size>=3 && size<=10) return size>1?size:0; return 0;", "size>1")
        self.exact(yes["state"], True)

    def test_nullness_is_conditioned_on_the_path(self):
        snippets = [
            ("view.java", "class V{int f(Row row){if(row==null)return 0; return row.width;}}"),
            ("view.ts", "function f(row:Row|null){if(row===null)return 0;return row.width}"),
            ("view.py", "def f(row):\n    if row is None:\n        return 0\n    return row.width"),
        ]
        for file, src in snippets:
            with self.subTest(file=file):
                item = facts(file, src, "row")["constraints"]
                self.assertTrue(item["complete"], item)
                self.assertEqual(item["nullness"], "non-null")
                self.assertIn("guard", {p["role"] for p in item["evidence"]})
        src = "def f(row):\n    if row is not None:\n        return 0\n    return row"
        item = facts("v.py", src, "row")
        self.exact(item["state"], None)
        self.assertEqual(item["constraints"]["nullness"], "null")

    def test_loop_widening_and_unknown_update(self):
        body = "int width=0; while(width<100000)width++; return width;"
        item = java(body)
        self.assertEqual(item["constraints"]["interval"]["lower"], 100000)
        self.unknown(item["state"])
        self.exact(java("int width=7; while(false)width++; return width;")["state"], 7)
        self.unknown(java("int width=2;while(++width<size){}return width;")["state"])

    def test_choices_for_switch_and_exception_handlers(self):
        cases = [
            ("switch(size){case 1:width=4; break; default:width=7;}", [4, 7]),
            ("switch(size){case 1:width=4;default:width=7;}", 7),
            ("try{width=4;}catch(Exception e){width=7;}", [4, 7]),
            ("try{width=4;}catch(Exception e){width=7;}finally{width=9;}", 9),
            ("try{width=4;}catch(Exception e){}", [1, 4]),
        ]
        for statement, expected in cases:
            with self.subTest(statement=statement):
                self.exact(java("int width=1; " + statement + " return width;")["state"], expected)

    def test_finally_preserves_or_overrides_a_pending_return(self):
        for body, expected in [
            ("int w=2; try{return w;} finally{w=3;}", 2),
            ("try{return 2;} finally{return 3;}", 3),
            ("try{if(flag)return 2;throw e;}finally{if(flag)return 3;}", 3),
        ]:
            src = "class View {int draw(boolean flag, RuntimeException e){" + body + "}}"
            with self.subTest(body=body):
                result = Inspector({"View.java": src}).at_position(
                    "View.java", 1, 18, unit=True, facts="state")["facts"]["state"]
                self.exact(result, expected)

    def test_no_unverified_conversion_or_partial_product(self):
        for body in ["byte width=2;return width;", "int width=2147483647;width++;return width;",
                     "int width=compact?0:2; width=8/width;return width;",
                     "int width=2; width=paint(size);return width;",
                     "int width=1; width=width<<3;return width;"]:
            with self.subTest(body=body):
                self.unknown(java(body)["state"])
        for decl in ["volatile int", "static int", "unsigned int"]:
            src = f"int draw(){{ {decl} width=2; return width;}}"
            self.unknown(facts("view.c", src, "width")["state"])

    def test_compact_ranges_are_sound_on_small_integer_models(self):
        for lo, hi, c, op in itertools.product(range(-3, 4), range(-3, 4), range(-3, 4),
                                              ("==", "!=", "<", ">", "<=", ">=")):
            if lo > hi:
                continue
            possibilities = {v for v in range(lo, hi + 1)
                             if binary(op, literal(v), literal(c), "java").values == (True,)}
            got = narrow(interval(lo, hi, frozenset()), op, c, "java")
            if got is None:
                self.assertFalse(possibilities)
            else:
                covered = set(range(got.lower, got.upper + 1))
                self.assertTrue(possibilities <= covered)
        self.assertIsNone(narrow(INT, "==", 2, "java").ref)
        self.assertFalse(join(literal(1), literal(True)).values)
        self.assertFalse(join(literal(1), UNKNOWN).values)

    def test_failure_is_local_to_the_expensive_fact(self):
        src = "def draw():\n    width=3\n    width+=2\n    return width"
        with patch("jstring.dataflow._Budget.spend", side_effect=Limit("data-flow work limit exceeded")):
            item = facts("view.py", src, "width", "state,syntax,reaching")
        self.unknown(item["state"])
        self.assertEqual(item["state"]["reasons"], ["data-flow work limit exceeded"])
        self.assertTrue(item["syntax"]["complete"] and item["reaching"]["complete"])

    def test_snapshot_isolation_and_no_cfg_for_cheap_literal(self):
        text = "def view():\n    width=1\n    width=5\n    return width"
        view = Inspector({"view.py": text})
        self.assertIsNone(view._dataflow)
        view.at("view.py", *span(text, "1"), facts="value")
        self.assertIsNone(view._dataflow)
        requests = [span(text, "width")] * 3
        items = view.at_many("view.py", requests, facts="state,constraints")
        self.assertEqual(len(view._dataflow.cache), 1)
        items[0]["facts"]["state"]["evidence"].clear()
        items[1]["facts"]["constraints"]["interval"]["lower"] = 99
        self.assertTrue(items[2]["facts"]["state"]["evidence"])
        self.assertEqual(items[2]["facts"]["constraints"]["interval"]["lower"], 5)
        updated = view.updated({"view.py": text.replace("=5", "=7")})
        self.assertIsNone(updated._dataflow)
        self.exact(updated.at("view.py", *requests[0], facts="state")["facts"]["state"], 7)
        self.exact(view.at("view.py", *requests[0], facts="state")["facts"]["state"], 5)

    def test_predeclared_type_shadowing_and_conditional_conversion(self):
        samples = [
            ("v.go", "package v\ntype int int8\nfunc f()int{var width int=127; width++; return width}"),
            ("v.rs", "type i32=i8;fn f()->i32{let mut width:i32=127;width+=1;width}"),
        ]
        for file, src in samples:
            with self.subTest(file=file):
                self.unknown(facts(file, src, "width")["state"])
        self.unknown(java("return true?3:2.0;", "true?3:2.0")["state"])
        self.exact(facts("v.cpp", "bool f(){return 1 && 3;}", "1 && 3")["state"], True)
        self.exact(facts("v.cpp", "bool f(){return 0 && 3;}", "0 && 3")["state"], False)

    def test_computed_callee_may_mutate_arguments(self):
        code = "def draw():\n    xs=[1]\n    return change(xs)(len(xs))"
        self.unknown(facts("view.py", code, "len(xs)")["state"])
        code = "def draw(flag):\n    xs=[1]\n    ys=[2]\n    a=xs if flag else ys\n    a+=[5]\n    return len(xs)"
        self.unknown(facts("view.py", code, "len(xs)")["state"])

    def test_go_fresh_struct_address_and_existing_local_address_are_distinct(self):
        code = ("package v\ntype Row struct{Width int}\nfunc draw()int{row:=&Row{Width:2};"
                "alias:=row;alias.Width=3;return row.Width}")
        self.exact(facts("view.go", code, "row.Width")["state"], 3)
        unknown = code.replace("alias:=row;", "p:=&row;p=nil;alias:=row;")
        self.unknown(facts("view.go", unknown, "row.Width")["state"])
