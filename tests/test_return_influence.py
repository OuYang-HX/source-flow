"""Whole-procedure versus selected normal-return observations."""
from copy import deepcopy
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_queue import select

FACT = "input_influence"
OPT = dict(model="returns", mask=1)
FILE = "page.py"
Q = "input-influence"


def answer(source, span=None, file=FILE, mask=1):
    raw = source.encode()
    text = (span if span is not None else source.strip()).encode()
    start = raw.index(text)
    q = Request(file, start, start+len(text), FACT, dict(OPT, mask=mask))
    return Inspector({file: raw}).decide(q).to_dict()


def fact(*args, **kwargs):
    return answer(*args, **kwargs)["answer"]["facts"][FACT]


class ReturnInfluence(TestCase):
    def test_whole_result_and_conditional_reach(self):
        code = "def paint(a, b):\n    if a: return b\n    return b\n"
        self.assertEqual(fact(code)["comparison"], "stable")
        alt = fact(code, "return b")
        self.assertEqual((alt["comparison"], alt["reached"]), ("reach-only", 2))
        self.assertEqual(fact(code, mask=2)["comparison"], "changes")
        self.assertEqual(fact(code, mask=3)["comparison"], "changes")
        self.assertEqual(fact(code.replace("if a", "if not a"))["comparison"], "stable")

    def test_whole_return_queue_and_evidence(self):
        src = "def paint(a, b):\n    t = 2\n    if a: t = 2\n    return t\n"
        raw = src.strip().encode()
        record = dict(file=FILE, ruleId="color", text=raw.decode(), range=dict(byteOffset=dict(start=0, end=len(raw))))
        report = review(None, {FILE: raw}, [record], whole_match=True, facts=FACT, contract=OPT)
        self.assertFalse(select(report, Q)[0], report)
        for key, value in (("reached", 2), ("evidence", []), ("scope", "bad")):
            edited = deepcopy(report)
            edited["items"][0]["after"]["facts"][FACT][key] = value
            self.assertTrue(select(edited, Q)[0])
        self.assertEqual(fact(src.replace("if a: t = 2", "if a: t = 4"))["comparison"], "changes")

    def test_ten_explicit_boolean_returns_and_witnesses(self):
        for ext, code, stmt in (
            ("java", "class P { boolean f(boolean x){ return x ^ x; } }", "return x ^ x;"),
            ("js", "function f(x){return x && !x;}", "return x && !x;"),
            ("ts", "function f(x:boolean){return x && !x;}", "return x && !x;"),
            ("ets", "function f(x:boolean):boolean{return x && !x;}", "return x && !x;"),
            ("tsx", "function f(x:boolean):boolean{return x && !x;}", "return x && !x;"),
            ("py", "def f(x): return x and not x", "return x and not x"),
            ("go", "package p\nfunc f(x bool) bool {return x && !x}\n", "return x && !x"),
            ("rs", "fn f(x:bool)->bool{return x && !x;}", "return x && !x"),
            ("c", "_Bool f(_Bool x){return x && !x;}", "return x && !x;"),
            ("cpp", "bool f(bool x){return x && !x;}", "return x && !x;")):
            with self.subTest(ext=ext):
                a = fact(code, stmt, "P." + ext)
                self.assertEqual((a["comparison"], a.get("reached")), ("stable", 2), a)
                changed = code.replace(stmt, stmt.replace("x ^ x", "x").replace("x && !x", "x").replace(
                    "x and not x", "x"))
                stmt2 = "return x" + (";" if stmt.endswith(";") else "")
                self.assertEqual(fact(changed, stmt2, "P."+ext)["changeWitness"], [0, 1])

    def test_rust_tail_with_and_without_early_exit(self):
        for code in ("fn paint(x:bool)->bool { x && !x }",
                     "fn paint(x:bool)->bool { if x {return false;} x }"):
            self.assertEqual(fact(code, file="p.rs")["comparison"], "stable")
        for code in ("fn paint(x:bool)->bool { x; }", "async fn paint(x:bool)->bool { x }"):
            self.assertEqual(answer(code, file="p.rs")["reason"], "unsupported")

    def test_unsupported_exits_and_budgets(self):
        for src in ("def f(x):\n    if x: return True\n", "def f(x): return None", "def f(x): return x,",
                    "def f(x): return unknown(x)", "def f(x): return [x]", "async def f(x): return x"):
            self.assertEqual(answer(src)["reason"], "unsupported", src)
        self.assertEqual(answer("def f(a,b,c,d,e,f,g,h,i): return a")["reason"], "exhausted")
