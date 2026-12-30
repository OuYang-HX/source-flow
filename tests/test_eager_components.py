"""Simultaneous component sources under explicit primitive arithmetic."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector, Reason, Request
from tests.test_component_returns import examples, task
from tests.test_local_components import rows, span

EAGER = dict(boundary="snapshot", selection="argument", returns="expressions", operators="eager")


def ask(source, token, contract=EAGER):
    file = "page.py"
    start = source.encode().index(token.encode())
    return Inspector({file: source}).decide(Request(file, start, start+len(token.encode()), "argument_sources", contract))


class EagerComponents(TestCase):
    def test_signed_return_in_ten_grammars(self):
        for ext, code in examples().items():
            with self.subTest(ext=ext):
                source = code.replace("(b+2)", "(-(b-2)*3)")
                view, req = task(source, ext)
                old = view.decide(req)
                self.assertEqual(old.reason, Reason.UNSUPPORTED)
                result = view.decide(replace(req, contract=dict(req.contract, operators="eager")))
                self.assertEqual(result.reason, Reason.SOLVED, result.diagnostics)
                graph = rows(result)
                self.assertEqual(graph["comparison"], "literal-only")
                self.assertCountEqual([span(source, n["site"]) for n in graph["nodes"] if n["kind"] == "literal"],
                                      ["2", "3", "7"])
                self.assertEqual(view.decide(req), old)

    def test_correlation_and_same_written_uses(self):
        source = ("def mark(a): return a\ndef paint(x,y): return mark((x-y) * (x<<1))\n"
                  "def first(p): return paint(p,1)\ndef second(q): return paint(2,q)\n")
        part = "(x-y) * (x<<1)"
        graph = rows(ask(source, part))
        self.assertEqual((graph["comparison"], graph["invocations"]), ("parameter-component", 2))
        self.assertEqual(len([n for n in graph["nodes"] if n["kind"] == "incoming-parameter"]), 2)
        self.assertEqual(rows(ask(source + "def third(): return paint(3,4)\n", part))["comparison"], "mixed")
        masks = [r["operator"] for r in graph["nodes"] if "operator" in r]
        self.assertCountEqual(masks, ["-", "*", "<<"])
        self.assertEqual(rows(ask(source.replace(part, "x-x"), "x-x"))["comparison"], "mixed")

    def test_validate_even_ignored_operands(self):
        source = "def mark(v): return v\ndef shade(x,y): return -x\ndef plot(n): return mark(@)\n"
        for ignored in ("(n+2)", "~n", "n//7", "n&2", "n|3", "n^1", "n%2", "n>>1"):
            part = "shade(4*2," + ignored + ")"
            with self.subTest(part=part):
                code = source.replace("@", part)
                graph = rows(ask(code, part))
                self.assertEqual(graph["comparison"], "literal-only")
                self.assertCountEqual([span(code, r["site"]) for r in graph["nodes"] if r["kind"] == "literal"],
                                      ["4", "2"])
        for ignored in ("(n:=4)", "n and 2", "n[0]", "n**2", "n < 2", "unknown(n)"):
            part = "shade(2," + ignored + ")"
            reply = ask(source.replace("@", part), part)
            self.assertEqual(reply.reason, Reason.UNSUPPORTED, ignored)
            self.assertEqual(rows(reply)["nodes"], [])

    def test_local_budget_and_input_errors(self):
        src = "def plot(n): return mark((n-1)%3)\n"
        options = dict(boundary="function", operators="eager", selection="argument")
        part = "(n-1)%3"
        self.assertEqual(rows(ask(src, part, options))["comparison"], "parameter-component")
        for bad in (False, "strict", ["eager"]):
            self.assertEqual(ask(src, part, dict(options, operators=bad)).reason, Reason.INVALID_INPUT)
        huge = "-".join(["n"] * 58)
        self.assertEqual(ask(src.replace(part, huge), huge, options).reason, Reason.EXHAUSTED)
        with patch("jstring.eager_operators.operation", side_effect=ValueError("bug")):
            with self.assertRaisesRegex(ValueError, "bug"):
                ask(src, part, options)
