"""Control dependence over parsed UI code and tiny synthetic graphs."""
import json
import unittest
from unittest.mock import patch

from jstring import Inspector
from jstring.dominance import dominance
from tests.test_control_plus import block, expanded


def parents_without_vertices(root, edges, allowed):
    """Independent small-graph oracle. Remove candidate dominators one at a time."""
    def visit(skip):
        seen, todo = set(), [root]
        while todo:
            i = todo.pop()
            if i != skip and i in allowed and i not in seen:
                seen.add(i)
                todo.extend(b for a, b in edges if a == i)
        return seen

    reachable = visit(None)
    strict = {i: set() for i in reachable}
    for candidate in reachable:
        for i in reachable - visit(candidate) - {candidate}:
            strict[i].add(candidate)
    return [max(strict.get(i, ()), key=lambda d: len(strict[d]), default=None)
            for i in range(4)], reachable


class DominanceTests(unittest.TestCase):
    def test_diamond_merge_and_labelled_dependencies(self):
        flow = expanded("python", """def render():
    if compact: title()
    else: subtitle()
    footer()
""")
        report = flow.with_dominance(flow.unit)
        test, left, right, join = [block(flow, token)
                                   for token in ("compact", "title", "subtitle", "footer")]
        self.assertTrue(report["complete"])
        parents, post = report["immediateDominators"], report["immediatePostDominators"]
        self.assertEqual([parents[i] for i in (0, test, left, right, join, 1)],
                         [None, 0, test, test, test, join])
        self.assertEqual([post[i] for i in (0, test, left, right, join, 1)],
                         [test, join, join, join, 1, None])
        self.assertCountEqual(report["controlDependencies"], [
            {"from": test, "to": left, "kind": "true"},
            {"from": test, "to": right, "kind": "false"}])

    def test_early_return_and_unreachable_nodes(self):
        flow = expanded("javascript", """function render() {
            if (done) return;
            paint();
            return 2;
            footer();
        }""")
        test, live, dead = [block(flow, token) for token in ("done", "paint", "footer")]
        report = flow.with_dominance(flow.unit)
        self.assertEqual(report["immediatePostDominators"][test], 1)
        self.assertIn({"from": test, "to": live, "kind": "false"}, report["controlDependencies"])
        for key in ("immediateDominators", "immediatePostDominators", "canReachExit"):
            self.assertIsNone(report[key][dead])
        self.assertFalse(any(e["to"] == dead for e in report["controlDependencies"]))

    def test_backedge_and_no_exit_region(self):
        flow = expanded("c", "void render(){ while (active) paint(); footer(); }")
        report = flow.with_dominance(flow.unit)
        test = block(flow, "active")
        self.assertIn({"from": test, "to": test, "kind": "true"}, report["controlDependencies"])
        self.assertEqual(report["immediatePostDominators"][test], block(flow, "footer"))

        flow = expanded("c", "void render(){ if (done) return; for (;;) paint(); }")
        report = flow.with_dominance(flow.unit)
        trapped = block(flow, "paint")
        self.assertTrue(report["complete"])
        self.assertFalse(report["canReachExit"][trapped])
        self.assertIsNone(report["immediatePostDominators"][trapped])
        self.assertEqual(report["immediatePostDominators"][block(flow, "done")],
                         block(flow, "return"))

    def test_independent_oracle_on_all_four_block_edge_sets(self):
        # Entry has no inputs and exit no outputs. Other nodes can self-loop.
        pairs = [(a, b) for a in (0, 2, 3) for b in (1, 2, 3)]
        for bits in range(1 << len(pairs)):
            edges = [pair for i, pair in enumerate(pairs) if bits & (1 << i)]
            result = dominance(dict(complete=True, blocks=range(4), edges=[
                {"from": a, "to": b, "kind": "next"} for a, b in edges]))
            dom, seen = parents_without_vertices(0, edges, range(4))
            post, _ = parents_without_vertices(1, [(b, a) for a, b in edges], seen)
            self.assertEqual(result["immediateDominators"], dom, edges)
            self.assertEqual(result["immediatePostDominators"], post, edges)

    def test_public_cache_isolated_and_redacted(self):
        src = 'function render(){switch(tab){case 1: caption("SecretLabel"); break;} footer()}'
        inspector = Inspector({"ui.js": src})
        start = src.index("SecretLabel")
        span = start, start + len("SecretLabel")
        with patch("jstring.control_plus.dominance", wraps=dominance) as counter:
            first = inspector.at("ui.js", *span, facts="control,dominance")["facts"]
            self.assertFalse(first["control"]["complete"])
            report = first["dominance"]
            self.assertTrue(report["complete"])
            encoded = json.dumps(report)
            for literal in ("SecretLabel", "caption", "footer", "render"):
                self.assertNotIn(literal, encoded)
            report["immediateDominators"].clear()
            report["controlDependencies"].clear()
            again = inspector.at("ui.js", *span, facts="dominance")["facts"]["dominance"]
            self.assertEqual(again, json.loads(encoded))
            self.assertEqual(counter.call_count, 1)

    def test_size_limits_do_not_return_partial_answers(self):
        for graph in [dict(complete=True, blocks=range(257), edges=[]),
                      dict(complete=True, blocks=range(3), edges=[{}] * 1025)]:
            report = dominance(graph)
            self.assertFalse(report["complete"])
            self.assertIn("limit", str(report["reasons"]))
            self.assertEqual(report["immediateDominators"], [])
            self.assertEqual(report["controlDependencies"], [])
