"""The public contract and language-specific literal replacement semantics."""
from dataclasses import replace
from unittest import TestCase

from jstring import Inspector, Request
from tests.test_input_influence import req

OPT = dict(transforms="literal")


def inspect(file, src, token="x", **opts):
    start = src.encode().rindex(b"y)")
    spec = dict(dict(model="separator", quote="'", escape="^", token=token, **OPT), **opts)
    q = Request(file, start, start+1, "text_structure", spec)
    d = Inspector({file: src}).decide(q).to_dict()
    if d["reason"] != "solved":
        return d["reason"]
    return d["answer"]["facts"]["text_structure"]["matching"]


PY = """def brush(a, b):
    fresh = a.replace(b, 'o')
    return fresh.replace('o', 'z')
def sketch(day):
    x = 'A' if day else 'B'
    label = brush(x, x)
    paint(label)
"""


class LiteralText(TestCase):
    def test_correlation_chaining_lexical_frames_and_cache(self):
        both = dict(helpers="locals", **OPT)
        base = req(PY)
        queries = [base, req(PY, **OPT), req(PY, helpers="locals"), req(PY, **both),
                   replace(base, fact="text_shape", contract=dict(both, symbol="z", region="any", minimum=1)),
                   req(PY, model="structure", check="leader", token="z", **both),
                   replace(base, fact="argument_sources",
                           contract=dict(both, boundary="function", choices="composed-text"))]
        queries += queries[::-1]
        files = {"tile.py": PY}
        fresh = [Inspector(files).decide(q).to_dict() for q in queries]
        batch = [d.to_dict() for d in Inspector(files).decide_many(queries)]
        self.assertEqual(fresh, batch)
        self.assertTrue(all(d["reason"] == "unsupported" for d in fresh[:3]))
        self.assertTrue(all(d["reason"] == "solved" for d in fresh[3:7]), fresh[3:7])
        self.assertEqual(fresh[3]["answer"]["facts"]["input_influence"]["comparison"], "stable")
        self.assertEqual(fresh[4]["answer"]["facts"]["text_shape"]["matching"], [0, 1])
        for q in (req(PY, transforms=None), req(PY, transforms="regex"),
                  req(PY, model="boolean", **OPT),
                  replace(base, fact="argument_sources", contract=dict(boundary="function",
                                                                     choices="boolean-text", **OPT))):
            self.assertEqual(Inspector(files).decide(q).to_dict()["reason"], "invalid_input")

    def test_python_active_rows_overlap_limit_and_expansion(self):
        def ask(expr, token="x"):
            s = "def page(b):\n    x = 'xxx' if b else 'xx'\n    y = " + expr + "\n    draw(y)\n"
            return inspect("p.py", s, token)
        self.assertEqual(ask("x.replace('x','',0)"), [0, 1])
        self.assertEqual(ask("x.replace('xx','')"), [1])
        self.assertEqual(ask("x.replace('x','o',2).replace('o','')"), [1])
        self.assertEqual(ask("x.replace('x' if b else 'xx', 'p' if b else 'x')"), [0])
        self.assertEqual(ask("x.replace('x','" + "p"*512 + "')"), "exhausted")
        for e in ("x.replace('', 'a')", "x.replace('x','y',b)", "x.replace('x',b)",
                  "x.replace('x', 'z', count=1)", "b.replace('x','z')", "x.format('x')"):
            self.assertEqual(ask(e), "unsupported", e)

    def test_js_literal_and_java_no_regex(self):
        js = 'function f(b){let s = b ? "xx" : "x"; let y = s.F; draw(y);}'
        java = 'class P { void f(boolean b){ String s = b ? "xx" : "x"; String y = s.F; draw(y);}}'
        for expr, expected in (('replace("x","")', [1]), ('replaceAll("x","")', []),
                               ('replace("x","$&")', "unsupported"), ('replace(/x/g,"")', "unsupported"),
                               ('replace?.("x","")', "unsupported"), ('replace("x","",1)', "unsupported")):
            self.assertEqual(inspect("p.js", js.replace("F", expr)), expected, expr)
        self.assertEqual(inspect("P.java", java.replace("F", 'replace("x","")')), [])
        self.assertEqual(inspect("P.java", java.replace("F", 'replaceAll("x","")')), "unsupported")

    def test_go_import_shadow_and_literal_limits(self):
        go = '''package p
import "strings"
func page(b bool){
    x := "x"
    if b { x = "xx" }
    y := strings.Replace(x,"x","",1)
    draw(y)
}
'''
        self.assertEqual(inspect("p.go", go), [1])
        for sample in (go.replace('import "strings"', ""), go.replace('"strings"', 'strings "other"'),
                       go.replace("x :=", 'strings := "s"\n    x :='), go.replace(",1)", ",01)"),
                       go.replace(",1)", ",b)"), go.replace("Replace(", "Change(")):
            self.assertEqual(inspect("p.go", sample), "unsupported", sample)
