"""Equivalent Go bindings are an explicit part of the ticket contract."""
import unittest

from tree_sitter import Parser

from jstring import Inspector, Reason, Request
from jstring.languages import grammar

BASE = """package art
func pick(a int, b int) int { return a }
func wrap(a int, b int) int { return pick(b,a) }
func stamp(i int) {}
"""
FILE = "art.go"


def exercise(head="var x int = 22; var y = 31; var z = wrap(x,y)", *, prefix=BASE,
             body="if flag { z=x }; stamp(z)", returns="forwarded"):
    text = prefix + "func line(flag bool) { " + head + "; " + body + " }"
    data = text.encode()

    def pos(item):
        start = data.index(item, len(prefix.encode()))
        return dict(start=start, end=start + len(item))

    spec = dict(initial=0, phase="exit", allowed=[0], tickets=[pos(b"22"), pos(b"31")],
                events=[dict(pos(b"stamp(z)"), next=[1, 1])], declarations="go-int")
    if returns:
        spec["returns"] = returns
    return Inspector({FILE: text}), Request(FILE, len(prefix.encode()), len(data), "alias_events", spec)


def decision(*args, **kwargs):
    view, request = exercise(*args, **kwargs)
    return view.decide(request)


class GoDeclarations(unittest.TestCase):
    def test_equivalent_forms(self):
        for line in ("x:=22; y:=31; z:=wrap(x,y)",
                     "var x=22; var y=31; var z=wrap(x,y)",
                     "var x int=22; var y int=31; var z int=wrap(x,y)",
                     "var x /*blue*/ int = (22); var y = 31; z:=wrap(x,y)",
                     "var (x int = 22;); var y = 31; var z=wrap(x,y)",
                     "var (\nx int = 22\n); var y = 31; var z=wrap(x,y)"):
            with self.subTest(line=line):
                result = decision(line)
                self.assertEqual(result.reason, Reason.SOLVED, result.diagnostics)
                fact = result.answer["facts"]["alias_events"]
                self.assertEqual(fact["states"], [[0, 1], [1, 0]])
                self.assertEqual(fact["reachedInputs"], 2)
                link = fact["slots"][2]["writes"][0]["returnLink"]
                self.assertEqual(link["parameterIndex"], 1)
                self.assertEqual(link["forwarded"][0]["parameterIndex"], 0)

    def test_grouped_initializer_with_missing_terminator_node(self):
        # tree-sitter-go may insert a missing token before ')'. Never
        # override the parser's error to compute an identity anyway.
        line = "var (x int = 22); var y = 31; var z=wrap(x,y)"
        view, item = exercise(line)
        answer = view.decide(item)
        source = BASE + "func line(flag bool) { " + line + "; if flag { z=x }; stamp(z) }"
        self.assertEqual(item.end, len(source.encode()))
        if Parser(grammar("go")).parse(source.encode()).root_node.has_error:
            self.assertEqual(answer.reason, Reason.INVALID_SOURCE)
            self.assertIsNone(answer.answer)
        else:
            self.assertEqual(answer.reason, Reason.SOLVED)
            self.assertEqual(answer.answer["facts"]["alias_events"]["states"], [[0, 1], [1, 0]])

    def test_local_copy_survives_rebinding(self):
        result = decision("var x = 22; var y int=31; var z int = x", body="x=y; stamp(z)", returns=None)
        self.assertEqual(result.reason, Reason.SOLVED, result.diagnostics)
        self.assertEqual(result.answer["facts"]["alias_events"]["states"], [[1, 0]])

    def test_declared_return_mode_is_preserved(self):
        self.assertEqual(decision(returns="parameters").reason, Reason.INDETERMINATE)
        self.assertEqual(decision("var x=22; var y=31; var z=pick(x,y)", returns="parameters").reason,
                         Reason.SOLVED)

    def test_outside_binding_contract(self):
        for line in ("var x,y=22,31; z:=x", "var x=22; var y =31; var z int; z=x",
                     "var x int8=22; var y=31; z:=x", "var x=22; var y=31; var z = x+y",
                     "var x=22; var y=31; var z = &x", "var x=22; var y=31; var z = z",
                     "var x=22; var y=31; var z = x; int := x", "const x=22; var y=31; z:=x"):
            with self.subTest(line=line):
                result = decision(line)
                self.assertNotEqual(result.reason, Reason.SOLVED)
                if result.answer is not None:
                    fact = result.answer["facts"]["alias_events"]
                    self.assertFalse(fact["complete"])
                    self.assertFalse(fact["slots"] or fact["states"] or fact["witnesses"])

    def test_package_type_shadow(self):
        result = decision("var x int=22; var y int=31; var z int = y",
                          prefix=BASE.replace("package art\n", "package art\ntype int = int8\n"), returns=None)
        self.assertNotEqual(result.reason, Reason.SOLVED)

    def test_contract_isolation(self):
        view, item = exercise()
        old = Request(FILE, item.start, item.end, item.fact, {k: v for k, v in item.contract.items()
                                                             if k != "declarations"})
        for jobs in ([item, old, item, old], [old, item, old, item]):
            results = view.decide_many(jobs)
            for job, output in zip(jobs, results, strict=True):
                self.assertEqual(output.reason, Reason.SOLVED if job is item else Reason.INDETERMINATE)
            self.assertEqual([r.to_dict() for r in results], [view.decide(r).to_dict() for r in jobs])

    def test_malformed_options(self):
        view, item = exercise()
        for value in (None, True, False, 1, [], "go", "int"):
            with self.subTest(value=value):
                option = dict(item.contract, declarations=value)
                res = view.decide(Request(FILE, item.start, item.end, item.fact, option))
                self.assertEqual(res.reason, Reason.INVALID_INPUT)

    def test_other_languages(self):
        src = "def draw(): pass"
        job = Request("x.py", 0, len(src), "alias_events", {"declarations": "go-int"})
        self.assertEqual(Inspector({"x.py": src}).decide(job).reason, Reason.INVALID_INPUT)
