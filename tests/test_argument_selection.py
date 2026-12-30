"""Whole positional arguments, independent of the registered evaluation sets."""

from unittest import TestCase

from jstring import Inspector, Reason, Request
from tests.test_component_returns import examples
from tests.test_local_components import rows, span


def select(src, expr, ext="py", *, expand=False, argument=True):
    file = "Page." + ext
    start = src.encode().rindex(expr.encode())
    contract = {"boundary": "function"}
    if argument:
        contract["selection"] = "argument"
    if expand:
        contract["returns"] = "expressions"
    query = Request(file, start, start + len(expr.encode()), "argument_sources", contract)
    return Inspector({file: src}).decide(query)


class ArgumentSelection(TestCase):
    def test_one_position_in_ten_grammars(self):
        for ext, template in examples().items():
            src = template.replace("shade(x,7)", "shade(x+8,7)")
            for expand in (False, True):
                with self.subTest(ext=ext, expand=expand):
                    decision = select(src, "x+8", ext, expand=expand)
                    self.assertEqual(decision.reason, Reason.SOLVED, decision.diagnostics)
                    graph = rows(decision)
                    self.assertEqual(graph["selection"], "argument")
                    self.assertEqual(graph["comparison"], "parameter-component")
                    self.assertEqual(span(src, graph["nodes"][graph["root"]]["site"]), "x+8")
                    self.assertCountEqual([span(src, n["site"]) for n in graph["nodes"]
                                           if n["kind"] in {"parameter", "literal"}], ["n", "8"])

    def test_expansion_starts_at_the_selected_call_only(self):
        src = ("def more(x): return x+2\n"
               "def paper(n): return draw(more(5),more(n))\n")
        self.assertEqual(select(src, "more(n)").reason, Reason.UNSUPPORTED)
        result = select(src, "more(n)", expand=True)
        self.assertEqual(result.reason, Reason.SOLVED, result.diagnostics)
        graph = rows(result)
        self.assertEqual(graph["nodes"][0]["kind"], "call-return")
        self.assertEqual(graph["comparison"], "parameter-component")
        self.assertNotIn("5", [span(src, n["site"]) for n in graph["nodes"]])

    def test_parentheses_and_default_read(self):
        src = "def paper(n): return draw((n+2),7)\n"
        self.assertEqual(select(src, "(n+2)").reason, Reason.SOLVED)
        self.assertEqual(rows(select(src, "7"))["comparison"], "literal-only")
        self.assertEqual(select(src, "n+2").reason, Reason.UNSUPPORTED)
        self.assertEqual(select(src, "n").reason, Reason.UNSUPPORTED)
        self.assertEqual(select(src, "(n+2)", argument=False).reason, Reason.UNSUPPORTED)
        old = select(src, "n", argument=False)
        self.assertEqual(old.reason, Reason.SOLVED)
        self.assertNotIn("selection", rows(old))

    def test_ambiguous_or_non_positional(self):
        for call in ("draw(n,*items)", "draw(n,size=2)", "box.draw(n)", "draw(size=n)",
                     "draw(n,(x:=2))", "draw(*(n,))", "draw(n+2)"):
            with self.subTest(call=call):
                self.assertEqual(select("def paper(n): return " + call + "\n", "n").reason,
                                 Reason.UNSUPPORTED)

    def test_argument_limit(self):
        src = "def paper(n): return draw(" + "1," * 64 + "n)\n"
        self.assertEqual(select(src, "n").reason, Reason.EXHAUSTED)
