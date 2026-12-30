"""Nested lexical jump targets and conditional normal-call continuations."""
from collections import Counter
from copy import deepcopy
from types import SimpleNamespace
import unittest

from evaluation.quality import switch_nested as oracle
from jstring.inspection import Inspector
from jstring.structure import enclosing
from jstring.switch_routes import describe


def _java(body, *, caught=False):
    before = ("class Palette { int shade(int n) {return n;}\n"
              "  int draw(int n, int color, boolean gate) {\n")
    after = "\nreturn color;\n} }"
    if caught:
        before += "try {"
        after = "} catch (RuntimeException e) {return n;}" + after
    selection = "switch(n) {case 1: " + body + " case 2: return color;}"
    file = "Palette.java"
    text = before + selection + after
    view = Inspector({file: text})
    node = view.evaluator.exact_node(file, len(before.encode()), len((before + selection).encode()))
    return view._ensure_flow(), file, node, view._unit(enclosing(node), "java")


class NestedSwitchTests(unittest.TestCase):
    def test_independent_completion_model_and_paths(self):
        data = oracle.register()
        self.assertEqual(data["inventory"]["status"], dict(direct=254, conditional=48, guard=36))
        counts = Counter()
        for q in data["queries"]:
            with self.subTest(case=q["id"]):
                view = Inspector({q["file"]: q["source"]})
                answer = oracle._read(view, q, "typed")
                graph = view.at(q["file"], **q["site"]["byteOffset"], facts="dominance")["facts"]["dominance"]
                self.assertTrue(oracle._score(answer, q, data["labels"][q["id"]], graph, counts))
        self.assertEqual((counts["directTP"], counts["directTN"], counts["conditionalTP"]), (64, 174, 48))

    def test_break_in_inner_switch_and_break_of_outer(self):
        inner = "switch(color) {case 2: break; default: shade(n); return n;}"
        for suffix, expected in (("", True), ("break;", False)):
            row = describe(*_java(inner + suffix))
            self.assertTrue(row["complete"])
            self.assertNotIn("underNormalCalls", row)
            self.assertEqual(row["groups"][0]["fallsThrough"], expected)
            self.assertEqual(row["assumptions"], oracle._DIRECT)

    def test_only_an_unconditional_path_can_back_a_direct_true(self):
        # The shorter route via the call needs a normal continuation.
        args = _java("if (gate) shade(n); else { color = 2; color = 3; }")
        row = describe(*args)
        self.assertTrue(row["complete"])
        path = row["groups"][0]["blockPath"]
        blocks = args[3].deep_cfg.block_nodes()
        self.assertTrue(all(b"shade" not in blocks[b].text for b in path))
        self.assertIn(b"color = 3;", [blocks[b].text for b in path])

    def test_structural_alternative_is_not_value_feasibility(self):
        # The CFG includes the condition's false successor for a literal.
        args = _java("if (true) { shade(n); break; }")
        row = describe(*args)
        self.assertTrue(row["complete"])
        self.assertIs(row["groups"][0]["fallsThrough"], True)
        graph = args[3].deep_cfg.describe(args[2])
        path = row["groups"][0]["blockPath"]
        self.assertTrue(any((edge["from"], edge["to"]) == tuple(path[-2:]) and edge["kind"] == "false"
                            for edge in graph["edges"]))
        self.assertIn("direct structural paths only, independent branch outcomes", row["assumptions"])

    def test_mixed_group_answers_remain_conditional(self):
        args = _java("shade(color); case 3: if (gate) { shade(n); break; } case 4: break;")
        row = describe(*args)
        self.assertFalse(row["complete"])
        self.assertTrue(row["defaultComplete"])
        self.assertEqual((row["groups"], row["assumptions"]), ([], []))
        self.assertTrue(row["reasons"])
        more = row["underNormalCalls"]
        self.assertEqual(more["assumptions"], oracle._CONDITIONAL)
        self.assertEqual([g["fallsThrough"] for g in more["groups"]], [True, True, False, False])
        more["groups"][0]["blockPath"].clear()
        self.assertTrue(describe(*args)["underNormalCalls"]["groups"][0]["blockPath"])

    def test_call_expression_contexts_and_handler_edges_are_guarded(self):
        for code, caught in (
            ("color = shade(n);", False), ("shade(shade(n));", False),
            ("shade(n++);", False), ("this.shade(n);", False),
            ("if (shade(n) > 0) break;", False), ("shade(n); break;", True),
            ("shade(1,2,3,4,5,6,7,8,9);", False),
        ):
            with self.subTest(code=code):
                row = describe(*_java(code, caught=caught))
                self.assertTrue(row["defaultComplete"])
                self.assertFalse(row["complete"])
                self.assertTrue(row["reasons"])
                self.assertNotIn("underNormalCalls", row)

    def test_disputed_cfg_edges_cannot_supply_a_route(self):
        flow, file, node, unit = _java("for (;;) { shade(color); break; }")
        original = unit.deep_cfg
        for kind in ("statement", "break"):
            with self.subTest(block=kind):
                graph = deepcopy(original.describe(node))
                target = next(i for i, b in enumerate(graph["blocks"]) if b["kind"] == kind)
                edge = next(e for e in graph["edges"] if e["from"] == target)
                if kind == "break":
                    edge["to"] = target
                else:
                    graph["edges"].append(dict(edge, kind="exception", to=1))
                altered = SimpleNamespace(describe=lambda n: graph, block_nodes=original.block_nodes)
                fake = SimpleNamespace(node=unit.node, lang=unit.lang, deep_cfg=altered)
                response = describe(flow, file, node, fake)
                self.assertFalse(response["complete"])
                self.assertNotIn("underNormalCalls", response)
                self.assertTrue(response["reasons"])
        self.assertTrue(describe(flow, file, node, unit)["underNormalCalls"]["complete"])


if __name__ == "__main__":
    unittest.main()
