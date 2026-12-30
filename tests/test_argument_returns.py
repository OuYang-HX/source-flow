"""Position evidence on inert drawing snippets."""
import unittest
from unittest.mock import patch

from jstring import Inspector, Reason, Request
from jstring.argument_sources import ArgumentSources, _Query
from jstring.structure import enclosing

FACT = "argument_sources"
OPTION = {"returns": "parameters"}
PY = """def pick(x,y): return y
def draw():
    col = 7
    row = pick(1,col)
    dot = pick(2,row)
    return dot
def other(): return pick(3,99)
"""
C = "int pick(int x,int y){return y;} int draw(){int col=7; int dot=pick(1,col); return dot;}"
TS = ("function pick(x:number,y:number):number{return y;} "
      "function draw():number{const col=7; const dot=pick(1,col); return dot;}")


def inspect(source=PY, file="a.py", view=None):
    view = view or Inspector({file: source})
    pos = source.rindex("dot")
    row = view.assess(file, pos, pos + 3, fact=FACT, contract=OPTION)
    return row["facts"][FACT]


def token(source, site):
    span = site["byteOffset"]
    return source[span["start"]:span["end"]]


class ReturnTests(unittest.TestCase):
    def test_languages(self):
        samples = dict(py=PY, c=C, cpp=C, java="class A {static " + C.replace(" int draw", " static int draw") + "}",
                       js=TS.replace(":number", ""), ts=TS, tsx=TS, ets=TS,
                       go="package p\nfunc pick(x,y int) int{return y}\nfunc draw() int{col:=7; dot:=pick(1,col); return dot}",
                       rs="fn pick(x:i32,y:i32)->i32{return y;} fn draw()->i32{let col=7; let dot=pick(1,col); return dot;}")
        for ext, source in samples.items():
            with self.subTest(ext=ext):
                result = inspect(source, "A." + ext)
                self.assertTrue(result["complete"], result["reasons"])
                path, = result["paths"]
                self.assertEqual(token(source, path["terminal"]["site"]), "7")
                steps = [step for step in path["steps"] if step["kind"] == "return-argument"]
                self.assertEqual(len(steps), 2 if ext == "py" else 1)
                for step in steps:
                    self.assertEqual(step["index"], 1)
                    self.assertEqual(token(source, step["returned"]), "y")
                    self.assertEqual(token(source, step["formal"]), "y")
                    self.assertNotEqual(step["returned"], step["formal"])
                    self.assertIn("pick(", token(source, step["target"]))
                    self.assertIn(token(source, step["argument"]), token(source, step["call"]))

    def test_closed_contract_and_detachment(self):
        view = Inspector({"a.py": PY})
        pos = PY.rindex("dot")
        args = ("a.py", pos, pos + 3)
        default = view.at(*args, facts=FACT)["facts"][FACT]
        self.assertEqual(default["paths"][0]["terminal"]["kind"], "opaque-call")
        weight = view._argument_sources._weight
        report = inspect(view=view)
        report["paths"][0]["steps"][1]["formal"].clear()
        decision = view.decide(Request(*args, FACT, OPTION))
        self.assertEqual(decision.reason, Reason.SOLVED)
        self.assertTrue(decision.answer["facts"][FACT]["paths"][0]["steps"][1]["formal"])
        self.assertEqual(view._argument_sources._weight, weight)
        self.assertEqual(default, view.at(*args, facts=FACT)["facts"][FACT])
        for obj in ({}, {"returns": True}, {"returns": "all"}, dict(OPTION, extra=1)):
            self.assertEqual(view.decide(Request(*args, FACT, obj)).reason, Reason.INVALID_INPUT)
        with patch("jstring.argument_returns._selection", side_effect=ValueError("unexpected")):
            with self.assertRaisesRegex(ValueError, "unexpected"):
                view.decide(Request(*args, FACT, OPTION))

    def test_mixed_incoming_and_return_edges(self):
        source = ("def place(dot): return dot\ndef pick(x,y): return y\n"
                  "def draw(row): return place(pick(1,row))\ndef frame(): return draw(8)\n"
                  "def other(): return pick(1,99)")
        result = inspect(source)
        self.assertTrue(result["complete"], result)
        path, = result["paths"]
        self.assertEqual([step["index"] for step in path["steps"]], [0, 1, 0])
        self.assertEqual(token(source, path["terminal"]["site"]), "8")

    def test_opaque(self):
        for source in (PY.replace("pick(2,row)", expr) for expr in
                       ("missing(2,row)", "pick(draw(),row)", "pick(outside,row)", "pick('a',row)",
                        "pick(1.5,row)", "pick(1,row+1)", "pick(1,2**5)", "pick(1,999999999999999999999999)")):
            with self.subTest(source=source):
                report = inspect(source)
                self.assertFalse(report["complete"])
                self.assertEqual(report["paths"][0]["terminal"]["kind"], "opaque-call")
        for source in (PY.replace("draw()", "draw(pick)"), PY.replace("return y", "x=1; return y"),
                       PY.replace("return y", "return y+1"), PY + "def pick(x,y): return x\n",
                       PY.replace("return y", "return outside"),
                       TS + "function side():number{pick=draw; return 0;}"):
            with self.subTest(source=source):
                report = inspect(source, "a.ts" if "function" in source else "a.py")
                self.assertFalse(report["complete"])
                self.assertTrue(report["reasons"])

    def test_shared_limits_on_warm_queries(self):
        view = Inspector({"a.py": PY})
        start = PY.rindex("dot")
        node = view.evaluator.exact_node("a.py", start, start + 3)
        unit = view._unit(enclosing(node), "python")
        callers = view._ensure_callers()

        def query(**limits):
            return _Query(ArgumentSources(callers, **limits), returns=True).run("a.py", node, unit)

        # Three copies, two projections, one terminal.
        self.assertTrue(query(max_sites=20, max_functions=2, max_depth=2)["complete"])
        for limits in (dict(max_sites=19), dict(max_depth=1), dict(max_functions=1),
                       dict(max_work=20), dict(max_paths=0)):
            self.assertTrue(query(**limits)["truncated"], limits)
        source = "def pick(x): return x\ndef draw():\n    v0=7\n" + "".join(
            f"    v{i}=pick(v{i-1})\n" for i in range(1, 8)) + "    dot=v7\n    return dot"
        self.assertTrue(inspect(source)["truncated"])

    def test_unresolved_sibling_cycle_and_cross_file(self):
        mixed = ("def place(dot): return dot\ndef pick(x,y): return x\n"
                 "def draw(): return place(pick(7,8))\ndef side(): return place(missing())")
        report = inspect(mixed)
        self.assertFalse(report["complete"])
        self.assertEqual(report["unresolvedSites"], 1)
        self.assertEqual([p["terminal"]["kind"] for p in report["paths"]], ["literal", "opaque-call"])
        cycle = "def pick(x): return x\ndef draw(dot): return draw(pick(dot))"
        self.assertEqual(inspect(cycle)["paths"][0]["terminal"]["kind"], "cycle")
        source = "from b import pick\ndef draw():\n    dot=pick(7)\n    return dot"
        view = Inspector({"a.py": source, "b.py": "def pick(x): return x"})
        terminal = inspect(source, view=view)["paths"][0]["terminal"]
        self.assertEqual((terminal["kind"], terminal["resolution"]), ("opaque-call", "bound"))

    def test_rendered_evidence_repeats_prefixes(self):
        source = ("def place(dot): return dot\ndef pick(x): return x\n" +
                  "".join(f"def draw{i}(): return place(pick({i}))\n" for i in range(30)))
        result = inspect(source)
        self.assertTrue(result["truncated"])
        self.assertFalse(result["complete"])
        self.assertEqual(len(result["paths"]), 256 // 9)
        self.assertIn("argument source evidence limit exceeded", result["reasons"])
