"""Independent small cases for matched call and return edges."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector, Reason
from jstring.callers import Callers
from tests.test_local_components import locate, rows, span

MODE = dict(boundary="function", returns="expressions")


def examples():
    code = {
        "py": "def shade(a,b):\n    return (b+2)\ndef paper(n):\n    x=n\n    tone=shade(x,7)\n    return tone\n",
        "js": "function shade(a,b){return (b+2);}function paper(n){let x=n;let tone=shade(x,7);return tone;}",
        "ts": ("function shade(a:number,b:number):number{return (b+2);}"
               "function paper(n:number):number{let x=n;let tone=shade(x,7);return tone;}"),
        "java": ("class Page {static int shade(int a,int b){return (b+2);}"
                 "static int paper(int n){int x=n;int tone=shade(x,7);return tone;}}"),
        "c": ("int shade(int a,int b){return (b+2);}"
              "int paper(int n){int x=n;int tone=shade(x,7);return tone;}"),
        "go": ("package art\nfunc shade(a int,b int) int{return (b+2)}\n"
               "func paper(n int) int{x:=n;tone:=shade(x,7);return tone}\n"),
        "rs": ("fn shade(a:i32,b:i32)->i32{(b+2)}"
               "fn paper(n:i32)->i32{let x=n;let tone=shade(x,7);tone}"),
    }
    return dict(code, cpp=code["c"], ets=code["ts"], tsx=code["ts"])


def task(src, ext="py"):
    file, query = locate(src, ext)
    return Inspector({file: src}), replace(query, contract=MODE)


def decide(src, ext="py"):
    view, query = task(src, ext)
    return view.decide(query)


def program(helpers, value):
    return helpers + "\ndef page(n):\n    tone=" + value + "\n    return tone\n"


class ComponentReturns(TestCase):
    def graph(self, src, label, ext="py"):
        decision = decide(src, ext)
        self.assertEqual(decision.reason, Reason.SOLVED, decision.diagnostics)
        part = rows(decision)
        self.assertTrue(part["complete"])
        self.assertEqual((part["comparison"], part["scope"], part["root"]),
                         (label, "function-return-components", 0))
        self.assertFalse(part["indexUsed"] or part["reasons"])
        nodes = part["nodes"]
        for i, n in enumerate(nodes):
            self.assertEqual(n["id"], i)
            if "frame" in n:
                frame = nodes[n["frame"]]
                self.assertEqual(frame["kind"], "call-return")
                self.assertLess(n["frame"], i)
            if n["kind"] in ("return-argument", "call-return"):
                dest, = n["edges"]
                child = nodes[dest["to"]]
                if n["kind"] == "call-return":
                    self.assertEqual(child["frame"], i)
                    self.assertEqual(n["returned"], child["site"])
                else:
                    self.assertEqual(frame.get("frame"), child.get("frame"))
                    self.assertEqual(n["argument"], child["site"])
                    self.assertEqual(span(src, n["formal"]), span(src, n["site"]))
        return nodes

    def reject(self, src, ext="py", reason=Reason.UNSUPPORTED):
        decision = decide(src, ext)
        self.assertEqual(decision.reason, reason, decision.diagnostics)
        part = rows(decision)
        self.assertTrue(part["reasons"])
        self.assertEqual((part["complete"], part["comparison"], part["nodes"]), (False, "unknown", []))

    def test_ten_grammars_ignore_unused_actual(self):
        with patch.object(Callers, "index", side_effect=AssertionError("reverse index requested")):
            for ext, src in examples().items():
                for sample, expected, leaf in ((src, "literal-only", "7"),
                                               (src.replace("x,7", "7,x"), "parameter-component", "n")):
                    with self.subTest(ext=ext, leaf=leaf):
                        nodes = self.graph(sample, expected, ext)
                        self.assertEqual(sorted(span(sample, n["site"]) for n in nodes
                                                if n["kind"] in ("parameter", "literal")), ["2", leaf])
                        call, = (n for n in nodes if n["kind"] == "call-return")
                        self.assertEqual(span(sample, call["returned"]), "(b+2)")
                        arg, = (n for n in nodes if n["kind"] == "return-argument")
                        self.assertEqual((arg["index"], span(sample, arg["formal"])), (1, "b"))

    def test_same_body_separate_invocations(self):
        start = "def more(x): return x+1\ndef again(y): return more(y)+more(y)"
        for value in ("again(5)+again(n)", "again(n)+again(5)"):
            src = program(start, value)
            nodes = self.graph(src, "parameter-component")
            calls = [n for n in nodes if n["kind"] == "call-return"]
            self.assertEqual(len(calls), 6)
            self.assertEqual(sum(c["comparison"] == "literal-only" for c in calls), 3)
            self.assertEqual(sum(c["comparison"] == "parameter-component" for c in calls), 3)
            self.assertEqual(len({n["frame"] for n in nodes if n["kind"] == "return-argument"}), 6)

    def test_unused_argument_of_an_inner_call_is_not_a_leaf(self):
        src = program("def flat(a,b): return 5\ndef mix(k): return flat(k,3)+4", "mix(n)")
        nodes = self.graph(src, "literal-only")
        self.assertEqual([span(src, n["site"]) for n in nodes
                          if n["kind"] in ("parameter", "literal")], ["5", "4"])
        self.assertFalse(any(n["kind"] == "return-argument" for n in nodes))

    def test_both_arms_and_only_one_consumed_actual(self):
        src = program("def shade(x): return x+x", "shade(n) if n else shade(1)")
        self.graph(src, "mixed")
        src = program("def shade(x): return x+x", "shade(2) if n else shade(1)")
        self.graph(src, "literal-only")

    def test_unsupported_callee_never_leaks_a_partial_answer(self):
        for helper in ("def ink(x): return x*3", "def ink(x): return -x", "def ink(x): return x+y",
                       "def ink(x): return x if x else 1", "def ink(x): return 'blue'",
                       "def ink(x): return ink(x)", "def ink(x): return mix(x)\ndef mix(y): return ink(y)",
                       "def ink(x): return 1\ndef ink(y): return y",
                       "def ink(x):\n    if x: return 5\n    return 2",
                       "def ink(x):\n    x=3\n    return x",
                       "@decorate\ndef ink(x):return 3", "async def ink(x):return 3"):
            with self.subTest(helper=helper):
                self.reject(program(helper, "7+ink(n)"))

    def test_unsupported_call_and_shadowing(self):
        begin = "def shade(a,b):return a+3"
        for expr in ("shade(n,other())", "shade(n,*xs)", "shade(a=1,b=2)", "shade(n,missing)",
                     "shade(n,1+2)", "shade(n)", "drawing.shade(n,2)"):
            with self.subTest(value=expr):
                self.reject(program(begin, expr))
        self.reject(begin + "\ndef paper(shade):\n    tone=shade(1,2)\n    return tone\n")
        self.reject(begin + "\ndef edit():\n    global shade\n    shade=RED\n"
                    + "def paper(n):\n    tone=shade(1,2)\n    return tone\n")
        self.reject("function shade(x){return x;}function draw(n){let tone=shade?.(n);return tone;}", "js")
        self.reject("int shade(int& x){return x;}int draw(int n){int tone=shade(n);return tone;}", "cpp")
        self.reject("int shade(int x){return x;}int draw(int n){int *p=&n;int tone=shade(n);return tone;}", "c")

    def test_depth_and_frame_count_are_independent(self):
        def chain(count):
            helpers = ["def h0(x):return x+1"]
            for i in range(1, count):
                helpers.append(f"def h{i}(x):return h{i-1}(x)")
            return program("\n".join(helpers), f"h{count-1}(n)")
        self.graph(chain(6), "parameter-component")
        self.reject(chain(7), reason=Reason.EXHAUSTED)
        with patch("jstring.component_returns._CALLS", 1):
            self.reject(program("def ink(x):return x+3", "ink(1)+ink(2)"), reason=Reason.EXHAUSTED)

    def test_contract_is_exact_and_detached(self):
        src = examples()["py"]
        view, query = task(src)
        basic = replace(query, contract={"boundary": "function"})
        self.assertEqual(view.decide(basic).reason, Reason.UNSUPPORTED)
        for obj in ({"returns": "expressions"}, dict(MODE, returns="parameters"), dict(MODE, boundary=None),
                    dict(MODE, returns=True), dict(MODE, extra=False)):
            self.assertEqual(view.decide(replace(query, contract=obj)).reason, Reason.INVALID_INPUT)
        expected = view.decide(query)
        a, b, c = view.decide_many([query, basic, query])
        self.assertEqual((a, b, c), (expected, view.decide(basic), expected))
        rows(a)["nodes"][1]["returned"]["byteOffset"]["start"] = 999
        self.assertEqual((c, view.decide(query)), (expected, expected))

    def test_cpp_pass_by_value_retains_index_exhaustion(self):
        from jstring.direct_calls import DirectCalls, IndexLimit
        for ext in ("cpp", "c", "java"):
            with self.subTest(ext=ext), patch.object(DirectCalls, "resolve", side_effect=IndexLimit()):
                self.reject(examples()[ext], ext, Reason.EXHAUSTED)

    def test_unexpected_internal_issue_is_visible(self):
        issue = ValueError("internal conversion")
        with patch("jstring.component_returns._return_value", side_effect=issue):
            with self.assertRaises(ValueError) as error:
                decide(examples()["py"])
        self.assertIs(error.exception, issue)
