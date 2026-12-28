"""Source-only lowering of small UI functions."""
import json
import unittest
from unittest.mock import patch

from jstring import Inspector
from jstring.inspection import _Unit
from tests.test_control import graph


def unit(lang, src):
    return _Unit(graph(lang, src).unit, lang)


def public(src, marker, facts="ir", ext="js"):
    file = "view." + ext
    data = src.encode()
    start = data.rindex(marker.encode())
    return Inspector({file: src}).at(file, start, start + len(marker.encode()), facts=facts)["facts"][facts]


class InstructionTests(unittest.TestCase):
    def test_ordered_reads_and_updates_across_grammars(self):
        for lang, src in [
            ("python", "def f(z):\n    x=1\n    y=x\n    x+=z\n    return x+y"),
            ("java", "class V {int f(int z){ int x=1,y=x; x+=z; return x+y; }}"),
            ("javascript", "function f(z){let x=1,y=x; x+=z; return x+y;}"),
            ("typescript", "function f(z:number){let x=1,y=x; x+=z; return x+y;}"),
            ("tsx", "function f(z:number){let x=1,y=x; x+=z; return x+y;}"),
            ("arkts", "function f(z:number){let x=1,y=x; x+=z; return x+y;}"),
            ("c", "int f(int z){int x=1,y=x; x+=z; return x+y;}"),
            ("cpp", "int f(int z){int x=1,y=x; x+=z; return x+y;}"),
            ("rust", "fn f(z:i32)->i32{let mut x=1; let y=x; x+=z; return x+y;}"),
            ("go", "package ui\nfunc f(z int) int {x:=1; y:=x; x+=z; return x+y}"),
        ]:
            with self.subTest(lang=lang):
                u = unit(lang, src)
                result = u.ir.describe(u.node)
                self.assertTrue(result["complete"], result["reasons"])
                self.assertEqual(len(result["slots"]), 3)
                ordered = sorted(result["instructions"], key=lambda row: row["byteOffset"]["start"])
                self.assertEqual([(i["op"], i.get("slot"), i["reads"]) for i in ordered], [
                    ("bind", 1, []), ("bind", 2, [1]),
                    ("invalidate", 1, [1, 0]), ("return", None, [1, 2])])
                same_statement = lang not in {"python", "go", "rust"}
                self.assertEqual(ordered[0]["block"] == ordered[1]["block"], same_statement)
                self.assertIs(u.cfg, u.ir.graph)
                self.assertIs(u.bindings, u.ir.bindings)
                self.assertNotIn("deep_cfg", vars(u))

    def test_catch_slot_and_throw_are_distinct_from_outer_parameter(self):
        src = """function render(err){
            try { throw err; }
            catch(err) { paint(err); }
            return err;
        }"""
        result = public(src, "err")
        self.assertTrue(result["complete"], result["reasons"])
        by_op = {i["op"]: i for i in result["instructions"]}
        self.assertEqual(by_op["throw"]["reads"], [0])
        self.assertEqual(by_op["catch"]["slot"], 1)
        self.assertEqual(by_op["expr"]["reads"], [1])
        self.assertEqual(by_op["return"]["reads"], [0])
        self.assertEqual(result["selectedBlocks"], [by_op["return"]["block"]])

    def test_iterator_binding_and_discarded_go_indices(self):
        for left, params, count in [("_, tab", "tab", 1), ("i, tab", "i,tab", 2)]:
            src = "package ui\nfunc f(tabs []int){for " + left + ":=range tabs {paint(" + params + ")}}"
            report = public(src, "tab", ext="go")
            self.assertTrue(report["complete"], report["reasons"])
            iteration = [i for i in report["instructions"] if i["op"] == "iterate"]
            self.assertEqual(len(iteration), count)
            self.assertEqual([i["slot"] for i in iteration], list(range(1, count + 1)))

    def test_guards_nested_writes_and_unsupported_forms_fail_closed(self):
        for lang, src in [
            ("java", "class V {void f(int x){ if (x=3) paint(x); }}"),
            ("javascript", "function f(x){while (++x < 4) paint(x);}"),
            ("javascript", "function f(x){for(;x=3;)paint(x);}"),
            ("javascript", "function f(x){if (item.width=3) paint(x);}"),
            ("javascript", "function f(x){let y=x ? (x=1) : 0;return y;}"),
            ("javascript", "function f(x){try {throw x++;}catch{paint(x);}}"),
            ("python", "def f(x):\n    if y:=x: return y"),
            ("python", "def f(tabs):\n    a,b=tabs\n    return a"),
            ("python", "def f():\n    try: paint()\n    except Bad as e: clear()\n    return e"),
            ("cpp", "void f(int x){int *ptr=&x; *ptr=1;}"),
            ("rust", "fn f(){let x=0;let x=1;paint(x);}"),
        ]:
            with self.subTest(lang=lang, src=src):
                u = unit(lang, src)
                report = u.ir.describe(u.node)
                self.assertFalse(report["complete"])
                self.assertTrue(report["reasons"])
                self.assertEqual(report["instructions"], [])
                self.assertNotIn("definitions", u.reaching.describe(u.node))

    def test_lazy_cached_public_reports_are_isolated_and_redacted(self):
        src = 'function render(active){let pad=active ? "PrivateTitle" : "Wide";return pad;}'
        start = src.rindex("pad")
        inspector = Inspector({"ui.js": src})
        with patch("jstring.ir.Instructions", side_effect=AssertionError):
            inspector.at("ui.js", start, start + 3, facts="syntax")
        for facts in ("ir", "reaching"):
            a, b = inspector.at_many("ui.js", [(start, start + 3)] * 2, facts=facts)
            report = a["facts"][facts]
            self.assertTrue(report["complete"], report["reasons"])
            for token in ("PrivateTitle", "Wide", "pad", "active", "render"):
                self.assertNotIn(token, json.dumps(report))
            report["instructions" if facts == "ir" else "definitions"].clear()
            self.assertNotEqual(a, b)
            self.assertEqual(b, inspector.at("ui.js", start, start + 3, facts=facts))

    def test_slot_and_cleanup_expansion_limits(self):
        many = ",".join(f"v{i}=1" for i in range(129))
        args = ",".join("pad" for _ in range(700))
        for body, reason in [
            ("let " + many + ";", "unit limit"),
            ("try{if(pad)return;paint();}finally{clear(" + args + ");}", "expansion limit"),
        ]:
            u = unit("javascript", "function f(pad){" + body + "}")
            self.assertIn(reason, str(u.ir.reasons))
            self.assertFalse(u.reaching.describe(u.node)["complete"])
