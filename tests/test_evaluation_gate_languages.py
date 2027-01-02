"""Compare the gate on a single brush flag read with the first input."""

from unittest import TestCase

from jstring import Inspector, Request


FACT = "evaluation_gate"
OPTIONS = dict(inputs="parameters", expected=["input", 0])
TEMPLATES = {
    "py": "def shade(a: bool, b: bool) -> bool:\n    return %s\n",
    "go": "package art\nfunc shade(a bool, b bool) bool { return %s }\n",
    "rs": "fn shade(a: bool, b: bool) -> bool { return %s; }",
    "c": "_Bool shade(_Bool a, _Bool b) { return %s; }",
    "cpp": "bool shade(bool a, bool b) { return %s; }",
    "java": "class Sheet { static boolean shade(boolean a, boolean b) { return %s; } }",
    "js": "function shade(a, b) { return %s; }",
    **{ext: "function shade(a: boolean, b: boolean): boolean { return %s; }"
       for ext in ("ts", "tsx", "ets")},
}


class EvaluationGateLanguages(TestCase):
    def test_short_circuit_gate_on_b(self):
        for ext, template in TEMPLATES.items():
            path = "Sheet." + ext
            for expr, reached, different, comparison in (
                ("a && b", 2, 0, "absent"),
                ("a || b", 2, 4, "present"),
                ("b && a", 4, 2, "present"),
            ):
                with self.subTest(path=path, expression=expr):
                    if ext == "py":
                        expr = expr.replace("&&", "and").replace("||", "or")
                    source = template % expr
                    data = source.encode()
                    start = data.index(b"b", data.index(b"return "))
                    request = Request(path, start, start + 1, FACT, OPTIONS)
                    fact = Inspector({path: source}).decide(request).answer["facts"][FACT]
                    self.assertEqual(fact["comparison"], comparison, fact.get("reasons"))
                    self.assertEqual(fact["reached"], reached)
                    self.assertEqual(fact["different"], different)
