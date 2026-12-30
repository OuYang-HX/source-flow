"""Finite-state statement observations. Fragments remain plain text."""
from dataclasses import FrozenInstanceError, replace
import json
import unittest

from evaluation.quality import event_protocol as registration
from jstring import Inspector
from jstring.dataflow import DataFlow
from jstring.event_protocol import ProtocolContract, _routes, describe
from jstring.structure import enclosing
from jstring.typed_calls import TypedCalls


def _request(source, events, target, rows, *, initial=0, allowed=(1,), phase="before", ext="js"):
    file = "Rehearsal." + ext
    view = Inspector({file: source})
    ev = view.evaluator
    flow = DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit)

    def at(text):
        start = source.encode().index(text.encode())
        node = ev.exact_node(file, start, start + len(text.encode()))
        if node is None:
            raise AssertionError("expected exact byte selection")
        return node

    steps = tuple(map(at, events))
    selected = at(target) if target is not None else enclosing(steps[0])
    unit = view._unit(enclosing(selected), ev.language_of(file))
    req = ProtocolContract(file, selected, steps, rows, initial, allowed, phase)
    return (flow, file, selected, unit), req


def _read(*args, **kwargs):
    params, req = _request(*args, **kwargs)
    return describe(*params, contract=req)


class EventProtocolTests(unittest.TestCase):
    def unknown(self, answer):
        self.assertIs(answer["complete"], False, answer)
        self.assertEqual((answer["status"], answer["phase"]), ("unknown", "unknown"))
        self.assertTrue(answer["reasons"])
        self.assertIsNone(answer["target"])
        for key in ("assumptions", "events", "states", "before", "after", "witnesses"):
            self.assertEqual(answer[key], [])

    def test_selected_transition_and_no_cross_query_aliasing(self):
        source = "// 彩排\nfunction show(ready) { if (ready) { tap(); } pose(); }"
        params, req = _request(source, ("tap();", "pose()"), "pose();", ((1, 1), (0, 0)), allowed=(0,))
        result = describe(*params, contract=req)
        self.assertEqual((result["before"], result["after"], result["status"]), ([0, 1], [0], "mixed"))
        self.assertEqual(result["events"][1]["block"], result["target"]["block"])
        self.assertEqual(result["events"][1]["byteOffset"]["start"], source.encode().index(b"pose"))
        self.assertNotIn("pose", json.dumps(result))
        self.assertNotIn("pose", repr(req))
        with self.assertRaises(FrozenInstanceError):
            req.phase = "after"
        result["states"].clear()
        result["events"][1]["byteOffset"].clear()
        result["witnesses"][0]["blocks"].clear()
        after = describe(*params, contract=replace(req, phase="after"))
        self.assertEqual((after["states"], after["status"]), ([0], "all"))
        self.assertTrue(after["witnesses"][0]["blocks"])
        self.assertTrue(after["events"][1]["byteOffset"])
        self.assertEqual(len(after["witnesses"]), 2)
        empty = describe(*params, contract=replace(req, allowed=()))
        self.assertEqual((empty["status"], empty["states"]), ("none", [0, 1]))
        self.assertEqual(describe(*params, contract=req)["states"], [0, 1])

    def test_return_event_before_transfer_and_merged_exit(self):
        source = "// 演示\nfunction show(rest) { if (rest) { tap(); return; } pose(); }\n"
        events = ("tap()", "return;", "pose()")
        rows = ((1, 1, 1), (2, 2, 2), (0, 0, 0))
        result = _read(source, events, "return;", rows, allowed=(2,), phase="after")
        self.assertEqual((result["before"], result["after"], result["status"]), ([1], [2], "all"))
        answer = _read(source, events, None, rows, allowed=(2,), phase="exit")
        self.assertEqual((answer["before"], answer["after"], answer["status"]), ([0, 2], [0, 2], "mixed"))
        self.assertEqual({w["blocks"][-2] for w in answer["witnesses"]},
                         {e["block"] for e in answer["events"][1:]})
        self.assertTrue(all(w["blocks"][-1] == 1 and not w["repeated"] for w in answer["witnesses"]))
        end = len(source.rstrip().encode())
        self.assertEqual(answer["target"]["byteOffset"], dict(start=end, end=end))

    def test_late_revisit_and_unreachable_exit(self):
        source = "void scene(void) { for (;;) { tap(); pose(); } }\n"
        cycle = (1, 2, 3, 4, 5, 6, 7, 0)
        result = _read(source, ("tap();",), "pose()", (cycle,), ext="c")
        self.assertEqual(result["states"], list(range(8)))
        self.assertEqual(result["status"], "mixed")
        visits = {(w["before"], w["repeated"]) for w in result["witnesses"]}
        self.assertEqual(visits, {(1, False)} | {(i, True) for i in range(8)})
        self.assertEqual(max(w["blocks"].count(result["target"]["block"]) for w in result["witnesses"]), 9)
        exit_ = _read(source, ("tap();",), None, (cycle,), ext="c", phase="exit")
        self.assertEqual(exit_["status"], "unreachable")
        self.assertTrue(exit_["complete"])
        self.assertEqual(exit_["witnesses"], [])

    def test_python_loop_else_and_continue(self):
        source = ("def draw(more, rest):\n    while more:\n        if rest:\n            break\n"
                  "        continue\n    else:\n        pose()\n")
        rows = ((1,) * 4, (2,) * 4, (3,) * 4)
        events = ("break", "continue", "pose()")
        result = _read(source, events, None, rows, ext="py", phase="exit")
        self.assertEqual(result["states"], [1, 3])
        again = _read(source, events, "continue", rows, ext="py", phase="after")
        self.assertEqual((again["before"], again["after"]), ([0, 2], [2]))
        self.assertEqual(again["status"], "none")

    def test_contract_identity_shape_and_duplicates(self):
        source = "function begin(){ rest(); } function act(){ tap(); pose(); }"
        args = (source, ("tap()", "pose()"), "pose();", ((0, 1), (1, 0)))
        params, req = _request(*args)
        other, stale = _request(*args)
        for invalid in (None, {}, stale, replace(req, events=(req.events[0], stale.events[1])),
                        replace(req, file="Other.js"), replace(req, events=list(req.events)),
                        replace(req, events=(req.events[1], req.node)), replace(req, events=(None, req.node)),
                        replace(req, transitions=((0, 1), (1, False))), replace(req, transitions=((1, 0), [1, 0])),
                        replace(req, transitions=((1, 0), (0,))), replace(req, transitions=()),
                        replace(req, allowed=(True,)), replace(req, allowed=(0, 0)),
                        replace(req, initial=1.0), replace(req, initial=-1), replace(req, phase="exit")):
            self.unknown(describe(*params, contract=invalid))
        self.unknown(describe(*params[:3], other[3], contract=req))
        self.unknown(_read(source, ("tap()", "rest()"), "pose()", args[3]))
        whole, exit_req = _request(source, args[1], None, args[3], phase="exit")
        self.unknown(describe(*whole, contract=replace(exit_req, phase="after")))
        self.unknown(describe(*whole, contract=replace(exit_req, node=other[3].node)))

    def test_partial_nested_and_opaque(self):
        for step in ("if (tap()) {}", "flag && tap();", "call(tap());", "let b = tap();",
                     "tap(); try { rest(); } finally { line(); }", "function inner(){ tap(); }"):
            source = "function draw(flag){ " + step + " pose(); }"
            self.unknown(_read(source, ("tap()",), "pose()", ((0, 1),)))
        source = "function draw(){ tap(); pose(); }"
        self.unknown(_read(source, ("tap",), "pose()", ((1, 1),)))
        self.unknown(_read(source, ("tap()",), "pose", ((1, 1),)))

    def test_witness_overflow_clears_partial_answers(self):
        source = "function draw(b, ready){ while(b){ if(ready){pose();}tap();" + "b=1;" * 150 + "} }"
        params, req = _request(source, ("tap()",), "pose()", ((1, 2, 3, 0),))
        first = describe(*params, contract=req)
        self.assertEqual(len(first["witnesses"]), 8)
        large = describe(*params, contract=replace(req, transitions=((1, 2, 3, 4, 5, 6, 7, 0),)))
        self.unknown(large)
        self.assertIn("witness", large["reasons"][0])
        self.assertEqual(describe(*params, contract=req), first)


class EventProtocolRegistrationTests(unittest.TestCase):
    def test_registered_sets_and_unbounded_laps(self):
        inputs, labels = registration.freeze()
        self.assertEqual((registration.digest(inputs), registration.digest(labels)),
                         (registration.INPUTS, registration.LABELS))
        self.assertEqual((len(inputs), sum(len(x.get("visits", ())) for x in labels)), (1165, 2143))
        plan = (registration.loop("a", "t"),)
        visits = registration.observations(plan, {"a": (1, 2, 3, 4, 5, 6, 7, 0)}, 0, "t")
        self.assertEqual(set(visits), {(1, 1, False)} | {(s, s, True) for s in range(8)})

    def test_replay_requires_valid_edges_and_prior_state(self):
        site = dict(file="Act.js", line=2, byteOffset=dict(start=50, end=55))
        label = dict(phase="after", events=[site], target=site, transitions=[[1, 0]], initial=0,
                     visits=[[0, 1, False], [1, 0, True]])
        graph = dict(complete=True, selected=[2, 2], edges=[[0, 2], [2, 3], [3, 2]])
        fact = dict(events=[dict(site, block=2)], target=dict(site, block=2),
                    witnesses=[dict(before=0, after=1, repeated=False, blocks=[0, 2]),
                               dict(before=1, after=0, repeated=True, blocks=[0, 2, 3, 2])])
        self.assertEqual(registration._audit(label, graph, fact), "correct")
        fact["witnesses"][1]["before"] = 0
        self.assertEqual(registration._audit(label, graph, fact), "incorrect-replay")
        fact["witnesses"][1]["blocks"].remove(3)
        self.assertEqual(registration._audit(label, graph, fact), "invalid-route")
        fact["witnesses"].pop()
        self.assertEqual(registration._audit(label, graph, fact), "wrong-visit-set")

    def test_two_state_maps_against_boolean_matrix_closure(self):
        # Exhaust all six possible edges from two statements to each other,
        # themselves and exit, and all pairs of two-state maps. Observe block 3.
        possible = [(a, b) for a in (2, 3) for b in (1, 2, 3)]
        maps = ((0, 0), (0, 1), (1, 0), (1, 1))
        for mask in range(64):
            edges = [(0, 2)] + [e for i, e in enumerate(possible) if mask & (1 << i)]
            report = dict(blocks=[{}, {}, {}, dict(reachable=(2, 3) in edges)],
                          edges=[{"from": a, "to": b} for a, b in edges])
            for x in maps:
                for y in maps:
                    matrix = [0] * 16
                    for src, dst in edges:
                        for bits in range(4):
                            old, seen = divmod(bits, 2)
                            new = (x if src == 2 else y if src == 3 else maps[1])[old]
                            index = 4 * dst + 2 * new + int(seen or src == 3)
                            matrix[4 * src + bits] |= 1 << index
                    for k in range(16):
                        for i in range(16):
                            if matrix[i] & (1 << k):
                                matrix[i] |= matrix[k]
                    expected = {(s, y[s], bool(r)) for s in (0, 1) for r in (0, 1)
                                if matrix[0] & (1 << (12 + 2 * s + r))}
                    result = _routes(report, 3, {2: x, 3: y}, 0)
                    self.assertEqual({(w["before"], w["after"], w["repeated"]) for w in result}, expected)


if __name__ == "__main__":
    unittest.main()
