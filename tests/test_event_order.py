"""Statement order on inert fragments. Never execute the source strings."""
from dataclasses import FrozenInstanceError
import json
import unittest

from evaluation.quality import event_order as protocol
from jstring import Inspector
from jstring.dataflow import DataFlow
from jstring.event_order import OrderContract, _routes, describe
from jstring.structure import enclosing
from jstring.typed_calls import TypedCalls


def _locations(source, before, target, ext="js"):
    file = "Page." + ext
    view = Inspector({file: source})
    ev = view.evaluator
    flow = DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit)

    def at(text):
        start = source.encode().index(text.encode())
        location = ev.exact_node(file, start, start + len(text.encode()))
        if location is None:
            raise AssertionError("test requires an exact syntax node")
        return location

    a, b = at(before), at(target)
    unit = view._unit(enclosing(b), ev.language_of(file))
    return (flow, file, b, unit), OrderContract(file, b, a)


def _query(*args):
    params, contract = _locations(*args)
    return describe(*params, contract=contract)


class EventOrderTests(unittest.TestCase):
    def assertUnknown(self, answer):
        self.assertIs(answer["complete"], False)
        self.assertTrue(answer["reasons"])
        self.assertEqual(answer["assumptions"] + answer["witnesses"], [])
        self.assertIsNone(answer["target"])
        self.assertIsNone(answer["predecessor"])
        for key in ("status", "firstVisit", "repeatVisit"):
            self.assertEqual(answer[key], "unknown")

    def test_direction_and_no_exposed_source_or_mutable_output(self):
        source = "// 🖌\nfunction layout() { chooseLine(); drawBar(); }"
        args, contract = _locations(source, "chooseLine()", "drawBar();")
        answer = describe(*args, contract=contract)
        self.assertEqual(answer["status"], "all")
        self.assertEqual(answer["firstVisit"], "all")
        self.assertEqual(answer["repeatVisit"], "unreachable")
        self.assertEqual(answer["target"]["line"], 2)
        self.assertEqual(answer["target"]["byteOffset"]["start"], source.encode().index(b"drawBar"))
        self.assertNotIn("chooseLine", json.dumps(answer))
        self.assertNotIn("drawBar", repr(contract))
        answer["witnesses"][0]["blocks"].clear()
        self.assertTrue(describe(*args, contract=contract)["witnesses"][0]["blocks"])
        self.assertEqual(_query(source, "drawBar();", "chooseLine()")["status"], "none")

    def test_same_event_first_and_repeat_with_two_aliases(self):
        source = "function layout(active) { while (active) { stroke(); } }"
        for a, b in (("stroke()", "stroke()"), ("stroke();", "stroke()"), ("stroke()", "stroke();")):
            result = _query(source, a, b)
            self.assertEqual(result["predecessor"]["block"], result["target"]["block"])
            self.assertEqual(result["status"], "mixed")
            self.assertEqual(result["firstVisit"], "none")
            self.assertEqual(result["repeatVisit"], "all")

    def test_one_lap_can_supply_a_later_predecessor(self):
        source = "def pen(flag):\n    while flag:\n        stroke()\n        offset = 1\n"
        result = _query(source, "offset = 1", "stroke()", "py")
        self.assertEqual(result["firstVisit"], "none")
        self.assertEqual(result["repeatVisit"], "all")
        self.assertEqual(result["status"], "mixed")

    def test_independent_structural_choices_and_all_four_histories(self):
        source = "function draw() { while (true) { if (false) { inset(); } line(); } }"
        result = _query(source, "inset()", "line()")
        self.assertTrue(result["complete"])
        self.assertIn("independent condition outcomes", result["assumptions"])
        self.assertEqual(result["firstVisit"], "mixed")
        self.assertEqual(result["repeatVisit"], "mixed")
        self.assertEqual({(w["prior"], w["repeated"]) for w in result["witnesses"]},
                         {(False, False), (True, False), (True, True), (False, True)})

    def test_no_target_and_no_order_in_disjoint_arms(self):
        source = "void draw(void) { for (;;) { line(); } border(); }"
        result = _query(source, "line();", "border();", "c")
        self.assertTrue(result["complete"])
        self.assertEqual(result["status"], "unreachable")
        self.assertEqual(result["witnesses"], [])
        arms = "function layout(hide) { if (hide) { return; } border(); }"
        self.assertEqual(_query(arms, "return;", "border()")["status"], "none")
        self.assertEqual(_query(arms, "border()", "return;")["status"], "none")

    def test_explicit_request_and_snapshot(self):
        source = "function place() { let size = 1; line(); }"
        params, c = _locations(source, "let size = 1;", "line()")
        _, stale = _locations(source, "let size = 1;", "line()")
        self.assertEqual(describe(*params, contract=c)["status"], "all")
        with self.assertRaises(FrozenInstanceError):
            c.file = "other.js"
        for other in (None, {}, stale, OrderContract(c.file, c.node, stale.predecessor),
                      OrderContract(c.file, c.predecessor, c.node),
                      OrderContract("Other.js", c.node, c.predecessor),
                      OrderContract(c.file, c.node, None)):
            self.assertUnknown(describe(*params, contract=other))
        self.assertUnknown(describe(*params[:3], None, contract=c))
        self.assertUnknown(_query("function left(){ ink(); } function right(){ line(); }",
                                  "ink()", "line()"))

    def test_never_lift_an_expression_to_its_enclosing_event(self):
        for expression in ("flag && ink();", "box(ink());", "if (ink()) { return; }", "let x = ink();"):
            with self.subTest(expression=expression):
                self.assertUnknown(_query(f"function place(flag) {{ {expression} line(); }}", "ink()", "line()"))
        self.assertUnknown(_query("function place(){ ink(); line(); }", "ink", "line()"))

    def test_unknown_for_opaque_and_unbounded_contexts(self):
        for body in ("try { trim(); } finally { tidy(); }", "line?.();", "function inside() { width(); }",
                     "tick();" * 260, " " * 16384):
            source = "function pen() { inset(); " + body + " stroke(); }"
            self.assertUnknown(_query(source, "inset()", "stroke()"))
        source = "#define N 2\nvoid pen(void) { frame(); dot(); }"
        self.assertUnknown(_query(source, "frame()", "dot()", "cpp"))


class OrderProtocolTests(unittest.TestCase):
    def test_all_three_vertex_relations_via_positive_length_reachability(self):
        # A second oracle for the graph step alone. Decompose paths at
        # their first B and, for repeat visits, append a nonempty B cycle.
        vertices = (2, 3, 4)
        pairs = [(x, y) for x in vertices for y in vertices]
        for mask in range(1 << len(pairs)):
            edges = [(0, 2)] + [edge for i, edge in enumerate(pairs) if mask & (1 << i)]

            def closure(omit=None):
                paths = {(x, y) for x, y in edges if omit not in (x, y)}
                for v in vertices:
                    paths |= {(x, y) for x, p in paths for q, y in paths if p == v == q}
                return paths

            paths = closure()
            without = {v: closure(v) for v in vertices}
            graph = dict(blocks=[dict(reachable=(0, i) in paths) for i in range(5)],
                         edges=[{"from": x, "to": y} for x, y in edges])
            for a, b in pairs:
                first_no = (0, b) in (paths if a == b else without[a])
                first_yes = (0, a) in without[b] and (a, b) in paths
                again_no = first_no and (b, b) in without[a]
                again_yes = ((first_yes and (b, b) in paths)
                             or ((0, b) in paths and (b, a) in paths and (a, b) in paths))
                bits = {(False, False): first_no, (True, False): first_yes,
                        (False, True): again_no, (True, True): again_yes}
                self.assertEqual({k for k in bits if bits[k]},
                                 {(w["prior"], w["repeated"]) for w in _routes(graph, a, b)})

    def test_registered_inputs_and_lap_bound(self):
        inputs, labels = protocol.freeze()
        self.assertEqual(protocol.digest(inputs), protocol.INPUTS)
        self.assertEqual(protocol.digest(labels), protocol.LABELS)
        self.assertEqual(len(labels), 738)
        for seq in protocol._PLANS:
            for a, b in ("xy", "yx", "xx", "yy"):
                self.assertEqual(protocol.observation(seq, a, b), protocol.observation(seq, a, b, 5))

    def test_independent_route_checks(self):
        a = dict(file="Box.js", line=1, byteOffset=dict(start=80, end=85))
        label = dict(status="mixed", firstVisit="none", repeatVisit="all", predecessor=a, target=a,
                     events=[dict(prior=False, repeated=False), dict(prior=True, repeated=True)])
        fact = dict(label, kind="event-order", complete=True, reasons=[], assumptions=protocol._ASSUMPTIONS,
                    target=dict(a, block=2), predecessor=dict(a, block=2))
        fact["witnesses"] = [dict(item, blocks=route) for item, route in
                             zip(fact.pop("events"), ([0, 2], [0, 2, 3, 2]))]
        row = dict(answer=fact, graph=dict(a=2, b=2, complete=True, edges=[[0, 2], [2, 3], [3, 2]]))
        self.assertEqual(protocol._check(label, row), "correct")
        fact["witnesses"][1]["blocks"].remove(3)
        self.assertEqual(protocol._check(label, row), "invalid-route")
        fact["witnesses"].pop()
        self.assertEqual(protocol._check(label, row), "wrong-event-set")
