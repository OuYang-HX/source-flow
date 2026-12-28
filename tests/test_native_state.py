"""Parsed native layout examples. These snippets are never built or run."""
import unittest
from unittest.mock import patch

from jstring import Inspector


def program(ext, source):
    file = "layout." + ext
    tool = Inspector({file: source + "\n"})
    root = tool.evaluator.root_of(file)
    if root.has_error:
        raise AssertionError(root)
    return tool, file, root.named_children[-1]


def report(ext, source):
    tool, file, fn = program(ext, source)
    return tool.at(file, *fn.byte_range, facts="state")["facts"]["state"]


class NativeStateTests(unittest.TestCase):
    def test_load_uses_the_target_and_value_at_the_read(self):
        source = """int draw(){
            int width=4, height=6;
            int *p=&width, *q=p;
            *q=8;
            int saved=*p;
            p=&height;
            (*p)++;
            *q=10;
            int after=height;
            return width;
        }"""
        for ext in ("c", "cpp"):
            with self.subTest(ext=ext):
                tool, file, fn = program(ext, source)
                early = source.index("*p;", source.index("saved"))
                later = source.index("height;", source.index("after"))
                end = source.rindex("width")
                reports = tool.at_many(file, [(early, early+2), (later, later+6), (end, end+5),
                                              fn.byte_range], facts="state,constraints")
                self.assertEqual([r["facts"]["state"]["value"] for r in reports], [8, 7, 10, 10])
                for row in reports:
                    state = row["facts"]["state"]
                    self.assertTrue(state["complete"])
                    self.assertEqual(row["facts"]["constraints"]["interval"],
                                     {"lower": state["value"], "upper": state["value"]})
                first = reports[0]["facts"]["state"]["evidence"]
                self.assertIn((4, "write"), {(s["line"], s["role"]) for s in first})
                self.assertTrue(all(s["line"] < 6 for s in first))
                final = reports[-1]["facts"]["state"]["evidence"]
                self.assertIn((8, "write"), {(s["line"], s["role"]) for s in final})
                self.assertFalse(any(s["line"] == 7 for s in final))

    def test_references_and_mutable_reborrows(self):
        for ext, source, expected in [
            ("cpp", """int draw(){ int width=2; int &ref=width; int &other=ref;
                                   auto p=&other; (*p)++; ref+=4; return other; }""", 7),
            ("c", "int draw(){int width; int *p; p=&width; *p=5; *p*=2; return *p;}", 10),
            ("rs", """fn draw()->i32{
                let mut width=3i32; let p=&mut width; let q=&mut *p;
                *q+=2; *q*=3; width
            }""", 15),
            ("rs", """fn draw()->i32{
                let mut width=1; let mut height=3; let mut p=&mut width;
                *p=7; p=&mut height; *p=8; let r=&width; *r
            }""", 7),
        ]:
            with self.subTest(ext=ext, source=source):
                result = report(ext, source)
                self.assertTrue(result["complete"], result)
                self.assertEqual(result["value"], expected)
                self.assertTrue({"write", "alias"} <= {s["role"] for s in result["evidence"]})

    def test_helper_arguments_and_nested_write_back(self):
        for ext, source in [
            ("c", """void grow(int *w,int step){*w+=step;}
                void layout(int *w){grow(w,3);}
                int draw(){int width=1; layout(&width); grow(&width,5); return width;}"""),
            ("cpp", """void grow(int &w,int step){w+=step;}
                void layout(int &w){grow(w,3);}
                int draw(){int width=1; layout(width); grow(width,5); return width;}"""),
            ("rs", """fn grow(w:&mut i32,step:i32){*w+=step;}
                fn layout(w:&mut i32){grow(w,3);}
                fn draw()->i32{let mut width=1;layout(&mut width);grow(&mut width,5);width}"""),
        ]:
            with self.subTest(ext=ext):
                result = report(ext, source)
                self.assertTrue(result["complete"], result)
                self.assertEqual(result["value"], 9)
                self.assertEqual({s["line"] for s in result["evidence"] if s["role"] == "callee"},
                                 {1, 2})
                self.assertEqual(sum(s["role"] == "call" for s in result["evidence"]), 3)

    def test_copy_reads_actual_storage_and_rebinding_stays_private(self):
        result = report("c", """void copy(int *dst,const int *src){*dst=*src;}
            void scratch(int *w){int temp=0; w=&temp; *w=3;}
            int draw(){
                int width=1, pad=8;
                int *p=&width;
                int *q=&pad;
                copy(p,q);
                scratch(p);
                return width;
            }""")
        self.assertTrue(result["complete"], result)
        self.assertEqual(result["value"], 8)
        self.assertEqual({s["line"] for s in result["evidence"] if s["role"] == "alias"}, {5, 6})

    def test_alias_uncertainty_and_nonlocal_objects_are_unknown(self):
        for ext, src in [
            ("c", "int draw(int *p){*p=8;return *p;}"),
            ("c", "int draw(int (*adjust)(int)){int w=1;int *p=&w;*p=8;return w;}"),
            ("c", "int draw(){int w=2; int *p=&w; p++;return w;}"),
            ("c", "int draw(){int w=2; int *p=&w; p=p+1;return w;}"),
            ("c", "int draw(){int *p; *p=4;return *p;}"),
            ("c", "int draw(){int w; int *p=&w; (*p)++;return w;}"),
            ("c", "int draw(){int w=1;int *p=&w; int **q=&p;**q=2;return w;}"),
            ("c", "int draw(){int w=2;int *p=&w;if(w)*p=4;return w;}"),
            ("c", "int draw(){int *p;{int w=1;p=&w;}return *p;}"),
            ("c", "int *draw(){int w=1;int *p=&w;return p;}"),
            ("cpp", "int draw(){int w=1; int &r=w; unknown(r);return w;}"),
            ("cpp", "int draw(){int w=1; const int &r=w; r=8;return w;}"),
            ("rs", "fn draw()->i32{let mut w=1;let p=&mut w;let q=&mut w;*p=2;*q=4;w}"),
            ("rs", "fn draw()->i32{let mut w=1;let p=&mut w;let copy=w;*p=9;w}"),
            ("rs", "fn draw()->i32{let mut w=1;let p=&raw mut w;w}"),
        ]:
            with self.subTest(ext=ext, src=src):
                result = report(ext, src)
                self.assertFalse(result["complete"], result)
                self.assertNotIn("value", result)

    def test_unsupported_integer_types_conversions_and_overflow(self):
        for ext, src in [
            ("cpp", "int draw(){signed int w=1; signed int *p=&w;*p=7;return w;}"),
            ("cpp", "int draw(){volatile int w=1;volatile int *p=&w;*p=7;return w;}"),
            ("cpp", "volatile int draw(){int w=1;int *p=&w;*p=7;return w;}"),
            ("cpp", "int draw(){short w=1;short &r=w;r=7;return w;}"),
            ("c", "int draw(){int w=1;int *p=&w;*p=(char)256;return w;}"),
            ("c", "int draw(){int w=32767;int *p=&w;(*p)++;return w;}"),
            ("rs", "type Width=i32; fn draw()->i32{let mut w:Width=1;let p=&mut w;*p=7;w}"),
            ("rs", "fn draw()->u32{let mut w:u32=1;let p=&mut w;*p=7;w}"),
            ("rs", "fn draw()->i32{let mut w=2147483647;let p=&mut w;*p+=1;w}"),
        ]:
            with self.subTest(ext=ext, src=src):
                self.assertFalse(report(ext, src)["complete"])

    def test_unknown_recursive_and_overlapping_calls_and_budgets(self):
        for src in [
            "void grow(int *w){grow(w);} int draw(){int w=1;grow(&w);return w;}",
            "void set(int *w,int *x){*w=*x;} int draw(){int w=1;set(&w,&w);return w;}",
            "int draw(){int w=1;int *p=&w;unknown(p);return w;}",
            "int draw(){int w=1;int *p=&w;" + "*p+=1;" * 65 + "return w;}",
            "void set(int *w){*w=8;} int draw(){int w=1;" + "set(&w);" * 33 + "return w;}",
        ]:
            with self.subTest(src=src):
                self.assertFalse(report("c", src)["complete"])

    def test_adapter_requires_a_proven_alias_and_current_snapshot(self):
        from jstring.native_state import describe
        from jstring.typed_calls import TypedCalls

        for source, expected in [
            ("int draw(){int width=1;return width;}", None),
            ("int draw(){int width=1;int *p=&width;*p=8;return width;}", 8),
        ]:
            tool, file, fn = program("c", source)
            unit = tool._unit(fn, "c")
            resolver = TypedCalls(tool.evaluator, unit_for=tool._unit)
            value = describe(file, fn, unit, evaluator=tool.evaluator, resolver=resolver, unit_for=tool._unit)
            self.assertEqual(value.values[0] if value else None, expected)
            fresh = tool.updated({file: "int draw(){return 2;}"})
            self.assertIsNone(describe(file, fn, unit, evaluator=fresh.evaluator, resolver=resolver,
                                       unit_for=fresh._unit))

    def test_native_cache_is_scoped_to_the_snapshot(self):
        source = "int draw(){int width=1;int *p=&width;*p=4;return width;}"
        tool, file, fn = program("c", source)
        first = tool.at(file, *fn.byte_range, facts="state")["facts"]["state"]
        first["evidence"].clear()
        with patch("jstring.native_state._Context.visit", side_effect=AssertionError):
            again = tool.at(file, *fn.byte_range, facts="state")["facts"]["state"]
            self.assertEqual(again["value"], 4)
            self.assertTrue(again["evidence"])
        fresh = tool.updated({file: source.replace("*p=4", "*p=9")})
        self.assertEqual(fresh.at(file, *fn.byte_range, facts="state")["facts"]["state"]["value"], 9)
