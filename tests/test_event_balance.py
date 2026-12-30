"""Static balance contracts on inert teaching fragments."""
from __future__ import annotations

from dataclasses import FrozenInstanceError, replace
import unittest

from evaluation.quality import event_balance as oracle
from jstring import Inspector
from jstring.event_balance import BalanceContract, describe
from jstring.structure import enclosing


def _request(source, events, target, *, initial=0, lower=0, upper=1, phase="before", file="Board.js"):
    view = Inspector({file: source})
    ev = view.evaluator

    def locate(text):
        start = source.encode().index(text.encode())
        node = ev.exact_node(file, start, start + len(text.encode()))
        if node is None:
            raise AssertionError("test did not select an exact node")
        return node

    sites = tuple(locate(text) for text, _ in events)
    node = locate(target) if target else enclosing(sites[0])
    args = view._ensure_flow(), file, node, view._unit(enclosing(node), ev.language_of(file))
    spec = BalanceContract(file, node, sites, tuple(delta for _, delta in events), initial, lower, upper, phase)
    return args, spec


def _answer(*args, **kwargs):
    params, spec = _request(*args, **kwargs)
    return describe(*params, contract=spec)


class EventBalanceTests(unittest.TestCase):
    def unknown(self, result):
        self.assertIs(result["complete"], False, result)
        self.assertEqual((result["status"], result["currentStatus"], result["phase"]), ("unknown",) * 3)
        self.assertTrue(result["reasons"])
        self.assertIsNone(result["target"])
        for field in ("assumptions", "before", "after", "balances", "events", "states", "witnesses"):
            self.assertEqual(result[field], [])

    def test_history_and_current_value_are_different_questions(self):
        source = "// 彩排\nfunction draw(flag) { if (flag) { drop(); add(); } check(); }"
        params, spec = _request(source, [("drop();", -1), ("add()", 1)], "check()")
        result = describe(*params, contract=spec)
        self.assertEqual((result["status"], result["currentStatus"], result["balances"]), ("mixed", "all", [0]))
        self.assertEqual(result["states"], [dict(balance=0, everOutside=b) for b in (False, True)])
        self.assertEqual(result["events"][0]["line"], 2)
        self.assertEqual(result["target"]["byteOffset"]["start"], source.encode().index(b"check"))
        self.assertNotIn("drop", repr(spec))
        self.assertNotIn("check", repr(result))
        self.assertIn("independent condition outcomes", result["assumptions"])
        result["states"].clear()
        result["witnesses"][0]["blocks"].clear()
        result["events"][0]["byteOffset"].clear()
        changed = describe(*params, contract=replace(spec, lower=-1))
        self.assertEqual(changed["status"], "all")
        self.assertTrue(changed["events"][0]["byteOffset"])
        self.assertTrue(changed["witnesses"][0]["blocks"])
        self.assertEqual(len(describe(*params, contract=spec)["states"]), 2)

    def test_observe_after_transition_and_include_initial(self):
        source = "function draw() { pick(); put(); }\n"
        events = [("pick()", 2), ("put();", -2)]
        initial = _answer(source, events, "pick();")
        self.assertEqual((initial["status"], initial["before"], initial["after"]), ("all", [0], [2]))
        self.assertFalse(initial["witnesses"][0]["everOutsideBefore"])
        self.assertTrue(initial["witnesses"][0]["everOutsideAfter"])
        moved = _answer(source, events, "pick()", phase="after")
        self.assertEqual((moved["status"], moved["currentStatus"], moved["balances"]), ("none", "none", [2]))
        done = _answer(source, events, None, phase="exit")
        self.assertEqual((done["status"], done["currentStatus"]), ("none", "all"))
        first = _answer(source, events, "put()", initial=-2, lower=0, upper=0)
        self.assertEqual(first["states"], [dict(balance=0, everOutside=True)])

    def test_finite_revisits_and_irrelevant_drift(self):
        source = "function draw(run) { while (run) { pick(); put(); } show(); }"
        events = [("pick()", 3), ("put()", -3)]
        first = _answer(source, events, "pick();")
        self.assertEqual(first["status"], "mixed")
        self.assertEqual({(w["repeated"], w["everOutsideBefore"]) for w in first["witnesses"]},
                         {(False, False), (True, True)})
        source = "function draw(run) { show(); while (run) { pick(); } }\n"
        events = [("pick();", -1)]
        self.assertEqual(_answer(source, events, "show()")["balances"], [0])
        self.unknown(_answer(source, events, None, phase="exit"))
        dead = "function draw(run) { while (run) { pick(); } return; show(); }"
        result = _answer(dead, events, "show()")
        self.assertTrue(result["complete"])
        self.assertEqual((result["status"], result["currentStatus"]), ("unreachable", "unreachable"))
        self.assertEqual(result["states"] + result["balances"] + result["witnesses"], [])

    def test_sparse_exact_values_and_integer_input_bounds(self):
        high = 2 ** 31 - 1
        events = [(f"place{i}();", high) for i in range(16)]
        source = "function draw() { " + " ".join(text for text, _ in events) + " show(); }"
        params, spec = _request(source, events, "show()", initial=high, upper=high)
        result = describe(*params, contract=spec)
        self.assertEqual(result["balances"], [17 * high])
        self.assertEqual(result["status"], "none")
        low = -(2 ** 31)
        negative = replace(spec, deltas=(low,) * 16, initial=low, lower=low)
        self.assertEqual(describe(*params, contract=negative)["balances"], [17 * low])
        for field, value in (("lower", low - 1), ("upper", high + 1), ("initial", 1 << 1500),
                             ("deltas", (False,) * 16), ("deltas", (high + 1,) * 16), ("initial", 1.0)):
            self.unknown(describe(*params, contract=replace(spec, **{field: value})))

    def test_pair_budget_and_total_witness_budget_are_separate(self):
        events = [(f"token{i}()", 1 << i) for i in range(6)]
        body = "".join("if (keep) { " + name + "; }" for name, _ in events)
        source = "function draw(keep) { " + body + " show(); }"
        result = _answer(source, events, "show()", upper=63)
        self.assertEqual(result["balances"], list(range(64)))
        # The last transition also counts, even for a before query.
        over = _answer(source, events + [("show()", 1)], "show();", upper=63)
        self.unknown(over)
        self.assertIn("state limit", over["reasons"][0])
        long = source.replace("show();", "skip();" * 129 + "show();")
        over = _answer(long, events, "show()", upper=63)
        self.unknown(over)
        self.assertIn("witness length", over["reasons"][0])

    def test_shape_phase_duplicates_and_tree_identity(self):
        source = "function draw() { mark(); step(); show(); }\n"
        params, spec = _request(source, [("mark()", 1), ("step()", -1)], "show();")
        _, stale = _request(source, [("mark()", 1), ("step()", -1)], "show();")
        with self.assertRaises(FrozenInstanceError):
            spec.initial = 4
        self.unknown(describe(*params))
        for change in (
                dict(events=()), dict(deltas=(0,)), dict(events=list(spec.events)), dict(deltas=[1, -1]),
                dict(events=spec.events * 10, deltas=spec.deltas * 10), dict(upper=-1), dict(phase="exit"),
                dict(phase="below"), dict(file="NotBoard.js"), dict(node=stale.node),
                dict(events=(spec.events[0], stale.events[1])), dict(events=(stale.events[0], spec.events[1]))):
            self.unknown(describe(*params, contract=replace(spec, **change)))
        self.unknown(_answer(source, [("mark()", 1), ("mark();", -1)], "show()"))
        self.unknown(_answer(source, [("mark", 1)], "show()"))
        self.unknown(_answer(source, [("mark()", 1)], None, phase="before"))
        split = "function earlier() { pick(); } function later() { show(); }"
        self.unknown(_answer(split, [("pick()", 1)], "show()"))

    def test_nested_calls_and_opaque_control_do_not_become_events(self):
        source = "function draw(run) { if (run) { show(pick()); } end(); }"
        self.unknown(_answer(source, [("pick()", 1)], "end()"))
        source = "function draw() { try { pick(); } finally { put(); } end(); }"
        self.unknown(_answer(source, [("pick()", 1)], "end()"))
        source = "fn draw() { pick(); show!(); finish() }\n"
        self.unknown(_answer(source, [("pick()", 1)], "finish()", file="Board.rs"))

    def test_independent_registration_projection_and_evidence(self):
        queries, labels = oracle.freeze()
        inventory = oracle.inventory(queries, labels)
        self.assertEqual((inventory["syntaxes"], inventory["queries"], inventory["texts"]), (10, 610, 160))
        self.assertEqual(inventory["expected"], dict(all=130, mixed=190, none=160, unreachable=20, unknown=110))
        result = oracle.run("typed")
        self.assertEqual(result["totals"], dict(conditional=500, protected=110))
        for counts in result["bySyntax"].values():
            self.assertEqual(counts, dict(conditional=50, protected=11))
        old = oracle._ask(queries[0], "protocol")
        self.assertEqual(oracle.grade(queries[0], labels[0], old), "conditional")
        damaged = result["rows"][0]
        damaged["answer"]["witnesses"][0]["everOutsideBefore"] = True
        self.assertEqual(oracle.grade(queries[0], labels[0], damaged), "invalid-evidence")
