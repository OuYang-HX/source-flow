"""Public entry points exercised on small inert source selections."""
import re
import unittest
from unittest.mock import patch

from jstring import Inspector
from jstring import contracts
from jstring.review_context import _fact_summary


def _span(text, match, *, last=False):
    i = (text.encode().rindex if last else text.encode().index)(match.encode())
    return {"start": i, "end": i+len(match.encode())}


def _at(view, file, span, fact, rule=None):
    if rule is None:
        return view.at(file, **span, facts=fact)
    return view.assess(file, **span, fact=fact, contract=rule)


class PublicTests(unittest.TestCase):
    def test_required_scope_is_explicit(self):
        expr = '"amber".startswith("am")'
        f, name = "palette.py", "text_comparison"
        src = "def draw():\n    return "+expr+"\n"
        i = Inspector({f: src})
        loc = _span(src, expr)
        first = _at(i, f, loc, name)
        raw = first["facts"][name]
        self.assertTrue(raw["complete"], raw)
        self.assertIsNone(raw["comparison"])
        self.assertTrue(raw["match"])
        self.assertFalse(raw["fullEqual"])
        self.assertEqual(_fact_summary(first)["facts"][name]["coverage"], "partial")
        row = _at(i, f, loc, name, {"required": "full-text"})
        self.assertEqual(row["facts"][name]["comparison"]["status"], "partial-match")
        self.assertEqual(first, _at(i, f, loc, name))
        with self.assertRaises(ValueError):
            _at(i, f, loc, name, {"required": True})

    def test_go_call_contract_resolves_only_supplied_target(self):
        caller, callee = "grid/draw.go", "grid/pixel.go"
        a = "package grid\nfunc draw(w,h int) { paint(h,w) }\n"
        b = "package grid\nfunc paint(left,top int) {}\n"
        view = Inspector({caller: a, callee: b})
        call = _span(a, "paint(h,w)")
        rule = dict(target=dict(file=callee, **_span(b, "paint")),
                    pairs=[dict(parameter=_span(b, p), source=_span(a, s))
                           for p, s in (("left", "w,"), ("top", "h"))])
        rule["pairs"][0]["source"]["end"] -= 1
        name = "argument_origins"
        plain = _at(view, caller, call, name)["facts"][name]
        self.assertTrue(plain["complete"], plain)
        self.assertNotIn("verdict", plain)
        checked = _at(view, caller, call, name, rule)["facts"][name]
        self.assertEqual(checked["verdict"], "permuted", checked)
        for row in checked["arguments"]:
            self.assertEqual(row["parameter"]["file"], callee)
            self.assertEqual(row["origin"]["file"], caller)
        for file in (caller, "unprovided.go", "grid/other.go"):
            wrong = dict(rule, target=dict(rule["target"], file=file))
            with patch("builtins.open", side_effect=AssertionError("contract must not read files")):
                self.assertFalse(_at(view, caller, call, name, wrong)["facts"][name]["complete"])
        self.assertEqual(plain, _at(view, caller, call, name)["facts"][name])
        self.assertTrue(contracts.parse('{"target":{"file":"grid/pixel.go"}}')["target"]["file"].endswith("pixel.go"))

    def test_rust_literal_and_call_order(self):
        text = "fn paint(x: i32, y: i32) {} fn draw(w: i32) { paint(w,2); }"
        name, file = "argument_origins", "grid.rs"
        view = Inspector({file: text})
        answer = _at(view, file, _span(text, "paint(w,2)"), name)["facts"][name]
        self.assertTrue(answer["complete"], answer)
        self.assertEqual([item["origin"]["byteOffset"] for item in answer["arguments"]],
                         [{"start": text.index("w:"), "end": text.index("w:")+1}, _span(text, "2", last=True)])

    def test_event_contract_does_not_overwrite_ordinary_unknown(self):
        src, name, f = "function draw(){ let size = 2; line(); }", "event_order", "display.js"
        view = Inspector({f: src})
        p = _span(src, "line()")
        contract = {"predecessor": _span(src, "let size = 2;")}
        row = _at(view, f, p, name, contract)
        data = row["facts"][name]
        self.assertEqual(data["status"], "all")
        self.assertTrue(data["witnesses"])
        self.assertTrue(data["assumptions"])
        self.assertFalse(_at(view, f, p, name)["facts"][name]["complete"])
        for bad in ({"start": True, "end": 5}, {"file": f, **contract["predecessor"]}, {}):
            with self.assertRaises(ValueError):
                _at(view, f, p, name, {"predecessor": bad})
        stale = _at(view, f, p, name, {"predecessor": {"start": 1, "end": 14}})
        self.assertEqual(stale["facts"][name]["status"], "unknown")

    def test_compact_context_carries_conditions(self):
        for file, src, part, name in (
            ("d.py", "def palette():\n    return ink\n    ink = 4\n", "ink", "binding_paths"),
            ("d.js", "function paint(fn){let ink=1;fn();return ink;}", "ink", "use_paths"),
            ("d.cpp", "struct Point { const int x; int *pen; };", "Point", "copy_members"),
            ("d.sql", "SELECT 5 AS x FROM grid ORDER BY 1;", "1", "sql_projection"),
        ):
            with self.subTest(name=name):
                view = Inspector({file: src})
                row = _at(view, file, _span(src, part), name)
                data = row["facts"][name]
                self.assertTrue(data["complete"], data)
                self.assertTrue(data["assumptions"])
                info = _fact_summary(row)["facts"][name]
                self.assertEqual(info["assumptions"], data["assumptions"])
                if name == "binding_paths":
                    self.assertEqual(info["status"], "missing")
                if name == "copy_members":
                    self.assertEqual((info["copyAssignment"], info["pointers"]), ("deleted", 1))

    def test_comparands_are_structural_not_evaluated(self):
        templates = {
            "py": "def f(a,b):\n    return %s\n",
            "java": "class Canvas { boolean f(int a, int b){return %s;} }",
            "js": "function f(a,b){return %s;}",
            "ts": "function f(a:number,b:number){return %s;}",
            "tsx": "function f(a:number,b:number){return %s;}",
            "ets": "function f(a:number,b:number){return %s;}",
            "go": "package grid\nfunc f(a,b int) bool {return %s}\n",
            "c": "int f(int a,int b){return %s;}",
            "cpp": "bool f(int a,int b){return %s;}",
            "rs": "fn f(a:i32,b:i32) -> bool { %s }",
            "sql": "SELECT a FROM grid WHERE %s;",
        }
        for lang, template in templates.items():
            for lhs, rhs, status in (("a", "a", "same"), ("a", "b", "different"),
                                     ("(a + b)", "(a+b)", "same"), ("(a+b)", "(b+a)", "different")):
                with self.subTest(lang=lang, left=lhs, right=rhs):
                    f, name = "a."+lang, "comparands"
                    expr = lhs+(" = " if lang == "sql" else " == ")+rhs
                    src = template % expr
                    view = Inspector({f: src})
                    row = _at(view, f, _span(src, expr), name)
                    data = row["facts"][name]
                    self.assertTrue(data["complete"], data)
                    self.assertEqual(data["status"], status)
                    self.assertNotIn("value", data)
                    self.assertEqual(data["domain"], "syntax")
                    self.assertEqual(data["left"]["byteOffset"], _span(src, lhs, last=False) if lhs != "a" else
                                     {"start": src.index(expr), "end": src.index(expr)+1})
                    self.assertEqual(data["right"]["byteOffset"], _span(src, rhs, last=True))
        for file, src, term in (("a.py", "a < b < c", "a < b < c"), ("a.js", "a = a;", "a = a"),
                                ("a.c", "int f(){return a+a;}", "a+a")):
            view = Inspector({file: src})
            self.assertFalse(_at(view, file, _span(src, term), "comparands")["facts"]["comparands"]["complete"])


class UseRunTests(unittest.TestCase):
    def test_index_keeps_exact_branch_effects_cycles_and_boundaries(self):
        prefix = "".join(f"let p{i}={i};" for i in range(48))
        middle = "if(flag){n+=1;}else{n+=2;}"*38
        for suffix in ("", "while(flag){n++;}", "fn();", "try { fn(); } catch {return p5;}",
                       "if(flag){return p8;}else{p9=2;}", "p10=9; return p11;", "return <span/>;"):
            with self.subTest(suffix=suffix):
                src = "function paint(n,flag,fn){"+prefix+middle+suffix+"}"
                file = "d.tsx"
                spans = [m.span(1) for m in re.finditer(r"let (p\d+)", src)]
                def run(order):
                    return Inspector({file: src}).at_many(file, order, facts="uses,use_paths")
                with patch("jstring.ecma_uses._suffixes", return_value=()):
                    expected = run(spans)
                self.assertEqual(run(spans), expected)
                self.assertEqual(run(spans[::-1])[::-1], expected)
                self.assertTrue(any(r["facts"]["use_paths"]["complete"] for r in expected)
                                or "<span/>" in suffix)
