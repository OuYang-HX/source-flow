"""Static Java conversions on inert layout fragments."""
import json
import unittest

from evaluation.quality.boxing import cases, run
from jstring import Inspector
from jstring.boxing import BoxingContract, describe
from jstring.dataflow import DataFlow
from jstring.typed_calls import TypedCalls


def _select(method, *, prefix="// 画布\r\nclass Sheet { ", extra=None):
    file = "Sheet.java"
    view = Inspector({file: prefix + method + " }\n", **(extra or {})})
    ev = view.evaluator
    node = ev.exact_node(file, len(prefix.encode()), len((prefix + method).encode()))
    assert node and node.type == "method_declaration", ev.source_error(file)
    unit = view._unit(node, "java")
    return DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit), file, node, unit


class BoxingTests(unittest.TestCase):
    def check(self, method, boxes, unboxes):
        args = _select(method)
        flow, file, node, unit = args
        before = json.dumps(unit.bindings.describe(node), sort_keys=True)
        measured = describe(*args)
        self.assertTrue(measured["complete"], measured)
        self.assertEqual(measured["kind"], "java-boxing-sites")
        self.assertEqual(measured["reasons"], [])
        self.assertTrue(measured["assumptions"])
        self.assertNotIn("comparison", measured)
        self.assertEqual(measured["byteOffset"], dict(start=node.start_byte, end=node.end_byte))
        self.assertEqual((measured["boxing"], measured["unboxing"], measured["count"]),
                         (boxes, unboxes, boxes + unboxes))
        self.assertEqual(len(measured["evidence"]), boxes + unboxes)
        checks = [(boxes + unboxes, "within-limit"), (2 ** 53 - 1, "within-limit")]
        if boxes + unboxes:
            checks.append((boxes + unboxes - 1, "over-limit"))
        for maximum, label in checks:
            contract = BoxingContract(file, node, maximum)
            self.assertEqual(describe(*args, contract=contract), dict(measured, comparison=label))
        self.assertEqual(json.dumps(unit.bindings.describe(node), sort_keys=True), before)
        self.assertNotIn("paint", json.dumps(measured))
        sites = []
        for evidence in measured["evidence"]:
            span = evidence["byteOffset"]
            expr = flow.ev.exact_node(file, span["start"], span["end"])
            self.assertIsNotNone(expr)
            sites.append((evidence["role"], evidence["context"], expr.text.decode()))
        return sites

    def unknown(self, args, contract=None):
        fact = describe(*args, contract=contract)
        self.assertFalse(fact["complete"], fact)
        self.assertTrue(fact["reasons"])
        self.assertEqual(fact["evidence"], [])
        self.assertFalse({"count", "boxing", "unboxing"} & fact.keys())
        if contract is not None:
            self.assertEqual(fact["comparison"], "unknown")

    def test_conversion_spans_and_assignment_contexts(self):
        sites = self.check("static Integer paint(int n) { Integer item = n; n = item; return (n); }", 2, 1)
        self.assertEqual(sites, [("boxing", "initializer", "n"), ("unboxing", "assignment", "item"),
                                 ("boxing", "return", "(n)")])
        sites = self.check("Integer paint(Integer n) { return n + n; }", 1, 2)
        self.assertEqual(sites, [("unboxing", "operand", "n"), ("boxing", "return", "n + n"),
                                 ("unboxing", "operand", "n")])

    def test_identity_primitive_and_reference_conversions(self):
        self.check("boolean paint(Integer a, Integer b) { return a == b; }", 0, 0)
        self.check("boolean paint(Integer a, long b) { return a == b; }", 0, 1)
        self.check("boolean paint(Boolean a, Boolean b) { return a == b; }", 0, 0)
        self.check("boolean paint(Boolean a, boolean b) { return a == b; }", 0, 1)
        self.check("Object paint(boolean n) { return n; }", 1, 0)
        self.check("Object paint(Boolean n) { return n; }", 0, 0)
        self.check("long paint(java.lang.Integer n) { return n; }", 0, 1)
        self.check("long paint(int n) { return n; }", 0, 0)

    def test_static_sites_even_when_evaluation_can_skip_or_stop(self):
        self.check("boolean paint(Boolean n) { return false && n; }", 0, 1)
        self.check("int paint() { Integer n = null; return n; }", 0, 1)
        self.check("Integer paint() { return null; }", 0, 0)
        self.check("void paint() { Integer a = 1; Integer b = 1; }", 2, 0)

    def test_unsupported_assignment_fails_the_whole_method(self):
        for method in (
            "Byte paint() { return 12; }",
            "Integer paint(int n) { Integer a = n; return Integer.valueOf(n); }",
            "Integer paint(int n) { Integer a = n; a += 1; return a; }",
            "Long paint(long n) { long a = n; return (Long)a; }",
            "int paint(int n) { return " + "(" * 17 + "n" + ")" * 17 + "; }",
            "void paint() { " + " ".join(f"Integer i{x} = 0;" for x in range(65)) + " }",
        ):
            args = _select(method)
            self.unknown(args)
            self.unknown(args, BoxingContract(args[1], args[2], 0))

    def test_unconfirmed_wrapper_or_scope(self):
        method = "Integer paint(Integer n) { return n; }"
        for prefix in ("class Sheet<Integer> { ", "class Integer { ", "class Sheet { class Integer {} ",
                       "class Sheet { int row; ", "import paint.Integer; class Sheet { "):
            self.unknown(_select(method, prefix=prefix))
        self.unknown(_select(method, extra={"Ink.java": "class Ink {}"}))

    def test_invalid_contract_or_stale_tree(self):
        method = "Integer paint(int n) { return n; }"
        args, other = _select(method), _select(method)
        for value in (False, None, 0.25, -1, "0", 2 ** 53):
            self.unknown(args, BoxingContract(args[1], args[2], value))
        self.unknown(args, BoxingContract("Panel.java", args[2], 1))
        self.unknown(args, BoxingContract(args[1], other[2], 1))
        self.unknown(args, {"maximum": 0})
        self.unknown((other[0], *args[1:]))
        self.unknown((*args[:3], other[3]))
        self.unknown((*args[:2], args[2].child_by_field_name("name"), args[3]))

    def test_fixed_protocol(self):
        report = run("measure", list(cases()))
        self.assertEqual(report["oracleSha256"], "50c43447df39212cabcd23c16f4c9c22ea023491876b88a00dbc3c6de5edbb1f")
        self.assertEqual(report["scores"]["nonzero"], {"methods": 66, "correct": 66})
        self.assertEqual(report["scores"]["zero"], {"methods": 39, "correct": 39})
        self.assertEqual(report["scores"]["unknown"], {"methods": 21, "correct": 21})
        self.assertEqual(report["sites"], {"boxing": 110, "unboxing": 53})
        self.assertEqual(report["comparisons"], {"over-limit": 66, "within-limit": 210,
                                                  "unknown": 42, "correct": 318})


if __name__ == "__main__":
    unittest.main()
