"""Written component closure and failure modes, independent of the registered data."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector, Reason, Request
from jstring.callers import Callers

FACT = "argument_sources"
OPTIONS = {"boundary": "function"}


def locate(src, ext="py", word="tone", first=False):
    file = "Page." + ext
    data = src.encode()
    start = (data.index if first else data.rindex)(word.encode())
    return file, Request(file, start, start+len(word.encode()), FACT, OPTIONS)


def query(src, ext="py", **kw):
    file, request = locate(src, ext, **kw)
    return Inspector({file: src}).decide(request)


def rows(decision):
    return decision.answer["facts"][FACT]


def span(source, point):
    byte = point["byteOffset"]
    return source.encode()[byte["start"]:byte["end"]].decode()


def text(src):
    return "def page(caption):\n    " + src.replace("\n", "\n    ") + "\n    return tone\n"


class LocalComponents(TestCase):
    def assert_complete(self, src, wanted, ext="py"):
        response = query(src, ext)
        self.assertEqual(response.reason, Reason.SOLVED, response.diagnostics)
        part = rows(response)
        self.assertTrue(part["complete"])
        self.assertFalse(part["reasons"] or part["indexUsed"])
        self.assertEqual((part["comparison"], part["root"]), (wanted, 0))
        found, nodes = set(), part["nodes"]

        def visit(i, active):
            self.assertNotIn(i, active)
            if i in found:
                return
            found.add(i)
            self.assertEqual(nodes[i]["id"], i)
            for edge in nodes[i].get("edges", ()):
                visit(edge["to"], active | {i})

        visit(0, set())
        self.assertEqual(found, set(range(len(nodes))))
        return [(n["kind"], span(src, n["site"])) for n in nodes
                if n["kind"] in ("literal", "parameter")]

    def test_simple_arithmetic(self):
        inputs = {"java": "class Page{ static int page(int n){ int x=n; int tone=x+7; return tone; } }",
                  "py": "def page(n):\n    x=n\n    tone=x+7\n    return tone",
                  "js": "function page(n){let x=n; const tone=x+7; return tone;}",
                  "ts": "function page(n:number): number { let x=n; const tone=x+7; return tone; }",
                  "c": "int page(int n){ int x=n; int tone=x+7; return tone; }",
                  "rs": "fn page(n:i32)->i32{ let x=n; let tone=x+7; tone }",
                  "go": "package art\nfunc page(n int) int {x:=n; tone:=x+7;return tone}\n"}
        inputs.update(cpp=inputs["c"], tsx=inputs["ts"], ets=inputs["ts"])
        with patch.object(Callers, "index", side_effect=AssertionError("caller index requested")):
            for ext, src in inputs.items():
                with self.subTest(ext=ext):
                    self.assertEqual(self.assert_complete(src, "parameter-component", ext),
                                     [("parameter", "n"), ("literal", "7")])

    def test_string_chain(self):
        for ext, s in (("py", text('x="青"\ntone=(x+"蓝")+x')),
                       ("java", 'class Page{ String f(String n){ String x="青"; String tone=(x+"蓝")+x;return tone;}}'),
                       ("go", 'package art\nfunc f(n string) string {x:="青";tone:=(x+"蓝")+x;return tone}\n'),
                       ("js", 'function f(n){let x="青";const tone=(x+"蓝")+x;return tone;}')):
            with self.subTest(ext=ext):
                self.assertEqual(self.assert_complete(s, "literal-only", ext),
                                 [("literal", '"青"'), ("literal", '"蓝"')])

    def test_shared_prefixes_do_not_expand_exponentially(self):
        src = text("\n".join(['v0="ink"'] + [f"v{i}=v{i-1}+v{i-1}" for i in range(1, 18)] + ["tone=v17"]))
        self.assertEqual(self.assert_complete(src, "literal-only"), [("literal", '"ink"')])
        data = rows(query(src))
        self.assertLessEqual(len(data["nodes"]), 56)
        self.assertNotIn("ink", str(data))

    def test_data_arms_exclude_control(self):
        src = text('tone = ("green" if caption else "blue")')
        self.assertEqual(self.assert_complete(src, "literal-only"), [("literal", '"green"'), ("literal", '"blue"')])
        for expr, expected in (('caption if caption else "blue"', "mixed"),
                               ('(caption if caption else "blue") + caption', "parameter-component"),
                               ('(caption if caption else "blue") + "y"', "mixed"),
                               ('"a" + caption', "parameter-component")):
            with self.subTest(expr=expr):
                self.assert_complete(text("tone = " + expr), expected)
        self.assert_complete(text('tone="amber"\nif caption: tone=caption'), "mixed")

    def test_same_spelling_distinct_scopes(self):
        src = 'function paint(n) {let tone=n; {let tone="a"; tone="b";} return tone;}'
        self.assertEqual(self.assert_complete(src, "parameter-component", "js"), [("parameter", "n")])
        self.assertEqual(self.assert_complete(text('caption="c"\ntone=caption'), "literal-only"),
                         [("literal", '"c"')])

    def test_open_write_or_unmodeled_alternative_prevents_any_answer(self):
        for src in (text("tone=caption * 2"), text("tone=3 if caption else choose()"),
                    text("if caption: tone=1"), text("tone=missing"), text("tone=1\ntone+=1"),
                    text("tone=1\nwhile caption: tone=tone+1"), text("tone=caption[0]"),
                    text('tone=f"{caption}"')):
            with self.subTest(src=src):
                result = query(src)
                self.assertEqual(result.reason, Reason.UNSUPPORTED)
                r = rows(result)
                self.assertEqual((r["complete"], r["comparison"], r["nodes"]), (False, "unknown", []))
                self.assertTrue(result.diagnostics)

    def test_no_parameter_alias_or_implicit_external_write(self):
        for ext, src in (("js", "function make(n){arguments[0]=2;let tone=n;return tone;}"),
                         ("cpp", "int f(int n){int &r=n;int tone=n;return tone;}"),
                         ("c", "int f(int n){int *r=&n;int tone=n;return tone;}"),
                         ("go", "package art\nfunc f(n int)(out int){tone:=out;return tone}\n"),
                         ("rs", "fn f(n:i32)->i32{let r=&n;let tone=n;tone}")):
            with self.subTest(ext=ext):
                self.assertEqual(query(src, ext).reason, Reason.UNSUPPORTED)

    def test_shape_and_selection(self):
        src = text('tone=caption+"z"')
        self.assertEqual(query(src, word="caption", first=True).reason, Reason.UNSUPPORTED)
        self.assertEqual(query(src, first=True).reason, Reason.UNSUPPORTED)
        file, task = locate(src)
        view = Inspector({file: src})
        for opts in ({}, {"boundary": "file"}, {"boundary": True}, dict(OPTIONS, returns="parameters")):
            self.assertEqual(view.decide(replace(task, contract=opts)).reason, Reason.INVALID_INPUT)

    def test_forward_and_reverse_order_detach(self):
        src = text('tone=caption+"z"') + 'def caller(): return page("sky")\n'
        file, item = locate(src)
        tasks = [item, replace(item, contract=None), replace(item, contract={"returns": "parameters"}), item]
        view = Inspector({file: src})
        expected = [Inspector({file: src}).decide(t) for t in tasks]
        batch = view.decide_many(tasks)
        self.assertEqual(batch, expected)
        rows(batch[0])["nodes"][0]["edges"].clear()
        self.assertEqual(batch[-1], expected[-1])
        self.assertEqual(view.decide_many(tasks[::-1]), expected[::-1])

    def test_budget_and_faults(self):
        src = text("\n".join(["v0=4"] + [f"v{i}=v{i-1}" for i in range(1, 55)] + ["tone=v54"]))
        result = query(src)
        self.assertEqual(result.reason, Reason.EXHAUSTED)
        self.assertFalse(rows(result)["nodes"])
        small = text("tone=caption")
        for bound in ("_NODES", "_LINKS"):
            with patch("jstring.local_components." + bound, 0):
                self.assertEqual(query(small).reason, Reason.EXHAUSTED)
        problem = ValueError("inside the solver")
        with patch("jstring.local_components._Local.writes", side_effect=problem):
            with self.assertRaises(ValueError) as ctx:
                query(small)
        self.assertIs(ctx.exception, problem)
