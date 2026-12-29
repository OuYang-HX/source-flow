"""Small source snapshots. Neither compile nor execute the teaching examples."""
from copy import deepcopy
import json
import unittest

from evaluation.quality import discarded as registered
from jstring import Inspector
from jstring.dataflow import DataFlow
from jstring.discarded import describe
from jstring.structure import enclosing
from jstring.typed_calls import TypedCalls


def _select(source, text, extension="js"):
    file = "Canvas." + extension
    view = Inspector({file: source})
    ev = view.evaluator
    start = source.encode().rindex(text.encode())
    expr = ev.exact_node(file, start, start + len(text.encode()))
    assert expr is not None, (ev.source_error(file), text)
    flow = DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit)
    return flow, file, expr, view._unit(enclosing(expr), ev.language_of(file))


def _query(*args):
    return describe(*_select(*args))


class DiscardedExpression(unittest.TestCase):
    def known(self, output, status):
        self.assertTrue(output["complete"], output)
        self.assertEqual(output["status"], status)
        for key, value in (("normal", True), ("sideEffects", False), ("reachable", True)):
            self.assertIs(output[key], value)
        self.assertEqual(output["evidence"][-1]["byteOffset"], output["byteOffset"])

    def unknown(self, output):
        self.assertTrue(output["reasons"], output)
        self.assertEqual(output, dict(complete=False, reasons=output["reasons"],
                                      kind="unknown", evidence=[], assumptions=[]))

    def test_same_value_two_contexts(self):
        for ext in ("js", "ts", "tsx", "ets"):
            for keyword, expected in (("", "discarded"), ("return ", "returned")):
                ending = "return false;" if not keyword else ""
                sig = ": boolean" if ext == "ets" else ""
                source = "function show()" + sig + " { " + keyword + "3 < 8; " + ending + " }"
                self.known(_query(source, "3 < 8", ext), expected)
        self.known(_query("def show():\n    4 * 3\n    return 0\n", "4 * 3", "py"), "discarded")
        self.known(_query("def show():\n    return 4 * 3\n", "4 * 3", "py"), "returned")

    def test_execution_order_binding_and_redaction(self):
        source = ("// 页面\nfunction render() { const wide = 72; const thin = wide - 9;\n"
                  "  if (thin < 7) { return 0; }\n  thin + 3;\n  return thin * 2;\n}")
        output = _query(source, "thin * 2")
        self.known(output, "returned")
        evidence = output["evidence"]
        self.assertEqual([e["role"] for e in evidence], ["entry", "binding", "binding", "test", "prior", "returned"])
        spans = [e["byteOffset"] for e in evidence]
        self.assertEqual([source.encode()[p["start"]:p["end"]].decode() for p in spans],
                         ["render", "wide", "thin", "(thin < 7)", "thin + 3", "thin * 2"])
        for name in ("thin", "wide", "render", "页面"):
            self.assertNotIn(name, json.dumps(output, ensure_ascii=False))
        self.unknown(_query(source, "0"))
        self.unknown(_query(source, "wide - 9"))

    def test_nested_branches_and_early_return(self):
        py = ("def show():\n    flag = 7 > 5\n    if flag:\n        if not flag:\n            return 11\n"
              "        else:\n            9 * 4\n            return 12\n    return 13\n")
        self.known(_query(py, "9 * 4", "py"), "discarded")
        self.known(_query(py, "12", "py"), "returned")
        self.unknown(_query(py, "11", "py"))
        self.unknown(_query(py, "13", "py"))
        self.unknown(_query("function show() { return 2; 3 + 8; }", "3 + 8"))

    def test_closed_short_circuit_and_unexecuted_opaque_syntax(self):
        for value in ("false && (1 / 0)", "true ? 6 : 1 / 0", "true || (1 / 0)"):
            self.known(_query("function show() { " + value + "; }", value), "discarded")
        for value in ("true ? 1 : click()", "false && click()", "true || openName",
                      "2n + 1", "1 / 0", "points[2]", "page.width", "draw()", "void 2", "item + 1"):
            self.unknown(_query("function show() { " + value + "; }", value))
        self.unknown(_query("function show(): boolean { return false && 1; }", "false && 1", "ets"))

    def test_directives_strings_and_script_completion(self):
        for text in ("2 * 4; 'use strict';", "'use strict'; 2 * 4;", "2 * 4\nreturn true;",
                     "if (true) 2 * 4;", "draw(); 2 * 4;"):
            self.unknown(_query("function show() { " + text + " }", "2 * 4"))
        for ext in ("js", "py"):
            self.unknown(_query("2 * 4", "2 * 4", ext))
        for body in ("2 * 4", "2 * 4\n    'title'", "'title'\n    2 * 4\n    return 0",
                     "if True:\n        2 * 4\n    return 0", "yield 1\n    2 * 4"):
            self.unknown(_query("def show():\n    " + body + "\n", "2 * 4", "py"))

    def test_full_operand_only_and_same_snapshot(self):
        source = "function show() { return (2 + 8); }"
        self.known(_query(source, "(2 + 8)"), "returned")
        self.unknown(_query(source, "2 + 8"))
        self.unknown(_query(source, "return (2 + 8);"))
        flow, file, node, unit = _select(source, "(2 + 8)")
        self.unknown(describe(flow, file, _select(source, "(2 + 8)")[2], unit))
        self.unknown(describe(flow, file, node, _select(source, "(2 + 8)")[3]))

    def test_mutable_dynamic_or_ambiguous(self):
        for src in ("function show(n) { return n; }", "function show() { let n = 2; return n; }",
                    "function show() { const n = n; return n; }",
                    "function show() { const n = 1; n++; return n; }",
                    "function show() { if (true) { const n = 1; return n; } }"):
            self.unknown(_query(src, "n"))
        for body in ("n = 1\n    n = 4", "n = load()", "n = 1 // 0", "n = 1\n    n += 1"):
            self.unknown(_query("def show():\n    " + body + "\n    return n", "n", "py"))

    def test_bounded(self):
        self.unknown(_query("function show() {" + "1;" * 48 + "return 8;}", "8"))
        self.unknown(_query(" " * 8192 + "function show() {return 8;}", "8"))
        expr = "(" * 18 + "8" + ")" * 18
        self.unknown(_query("function show() {return " + expr + ";}", expr))
        bindings = "".join(f"const n{i} = 8;" for i in range(17))
        self.unknown(_query("function show() {" + bindings + "return n16;}", "n16"))

    def test_registry_and_scoring(self):
        inputs, labels = registered.freeze()
        self.assertEqual((registered.digest(inputs), registered.digest(labels)),
                         (registered.INPUTS, registered.LABELS))
        self.assertEqual(registered.summary(inputs, labels)["distinct"], 495)
        expected = next(item["expected"] for item in labels if item["expected"])
        changed = deepcopy(expected)
        changed["evidence"][0]["line"] += 1
        self.assertEqual(registered.project(expected, dict(answer=changed)), "evidence-mismatch")
        self.assertEqual(registered.project(None, dict(answer=expected)), "unexpected")
        self.assertEqual(registered.project(None, dict(missing="no-root")), "unavailable")
        with self.assertRaises(ValueError):
            registered.score(labels, dict(inputs=registered.INPUTS, rows=[]))


if __name__ == "__main__":
    unittest.main()
