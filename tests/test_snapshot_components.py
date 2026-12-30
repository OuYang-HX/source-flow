"""Caller-sensitive structural evidence in a supplied drawing snapshot."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector, Reason, Request
from jstring.callers import Callers
from tests.test_local_components import rows, span

SNAPSHOT = dict(boundary="snapshot", returns="expressions")
BASE = "def add(x): return x+2\ndef draw(n):\n    tone=add(n)\n    return tone\n"


def request(source, token="tone", *, file="a.py", argument=False):
    pos = source.encode().rindex(token.encode())
    options = dict(SNAPSHOT, selection="argument") if argument else SNAPSHOT
    return Request(file, pos, pos+len(token.encode()), "argument_sources", options)


class SnapshotComponents(TestCase):
    def solve(self, source, expected, **kw):
        pos = request(source, **kw)
        view = Inspector({pos.file: source})
        result = view.decide(pos)
        self.assertEqual(result.reason, Reason.SOLVED, result.diagnostics)
        graph = rows(result)
        self.assertEqual(graph["comparison"], expected)
        self.assertEqual(graph["scope"], "snapshot-return-components")
        self.assertEqual((graph["root"], graph["complete"], graph["reasons"]), (0, True, []))
        self.assertTrue(graph["assumptions"])
        nodes = graph["nodes"]
        seen = set()

        def visit(idx, active):
            self.assertNotIn(idx, active)
            if idx in seen:
                return
            seen.add(idx)
            self.assertEqual(nodes[idx]["id"], idx)
            for edge in nodes[idx].get("edges", []):
                visit(edge["to"], active | {idx})

        visit(0, set())
        self.assertEqual(len(seen), len(nodes))
        return graph

    def test_callers_helpers_and_unrelated_invocations(self):
        s = BASE + "def board(): return draw(9)\ndef spare(): return add(73)\n"
        graph = self.solve(s, "literal-only")
        self.assertEqual((graph["invocations"], graph["openParameters"]), (1, 0))
        self.assertTrue(graph["indexUsed"])
        leaves = [span(s, n["site"]) for n in graph["nodes"] if n["kind"] == "literal"]
        self.assertCountEqual(leaves, ["9", "2"])
        self.assertEqual(self.solve(BASE, "parameter-component")["openParameters"], 1)
        mixed = self.solve(s + "def copy(x): return draw(x)\n", "mixed")
        self.assertEqual((mixed["invocations"], mixed["openParameters"]), (2, 1))

    def test_whole_argument_through_two_return_scopes(self):
        source = ("def mark(a): return a\ndef add(x): return x+2\n"
                  "def picture(n): return mark(add(n))\ndef board(): return picture(add(7))\n")
        graph = self.solve(source, "literal-only", token="add(n)", argument=True)
        self.assertEqual(graph["selection"], "argument")
        calls = [row for row in graph["nodes"] if row["kind"] == "call-return"]
        self.assertEqual(len(calls), 2)
        self.assertEqual(len({row["id"] for row in calls}), 2)

    def test_correlated_incoming_arguments_cannot_create_a_literal_call(self):
        source = ("def draw(x,y):\n    tone=x+y\n    return tone\n"
                  "def top(a): return draw(a,1)\ndef side(b): return draw(2,b)\n")
        graph = self.solve(source, "parameter-component")
        incoming = [n for n in graph["nodes"] if n["kind"] == "incoming-parameter"]
        self.assertEqual([n["comparison"] for n in incoming], ["mixed", "mixed"])
        groups = [[(e["invocation"], e["call"]) for e in n["edges"]] for n in incoming]
        self.assertEqual(groups[0], groups[1])
        self.assertEqual(graph["invocations"], 2)
        self.solve(source + "def bottom(): return draw(5,6)\n", "mixed")
        self.solve(source.replace("def top", "def pair(l,r): return draw(l,r)\ndef top")
                   .replace("draw(a,1)", "pair(a,1)").replace("draw(2,b)", "pair(2,b)"),
                   "parameter-component")

    def test_local_graph_skips_global_index_until_needed(self):
        source = BASE.replace("add(n)", "add(8)") + "def other(): return missing()\n"
        with patch.object(Callers, "index", side_effect=AssertionError):
            result = self.solve(source, "literal-only")
        self.assertEqual((result["indexUsed"], result["unresolvedSites"]), (False, None))

    def test_no_partial_conclusion_on_unknown_or_recursive_edges(self):
        for tail in ("def top(k): return draw(k*2)\n", "def top(): return draw(missing())\n",
                     "def top(): return missing()\n", "def top(k): return draw(top(k))\n"):
            with self.subTest(tail=tail):
                src = BASE + tail
                result = Inspector({"a.py": src}).decide(request(src))
                self.assertEqual(result.reason, Reason.UNSUPPORTED, result.diagnostics)
                self.assertEqual(rows(result)["nodes"], [])
                self.assertEqual(rows(result)["comparison"], "unknown")
        source = "def draw(n):\n    tone=n\n    return draw(tone)\n"
        self.assertEqual(Inspector({"a.py": source}).decide(request(source)).reason, Reason.UNSUPPORTED)

    def test_limits_are_shared_and_failures_propagate(self):
        s = BASE + "def board(): return draw(9)\n"
        view, item = Inspector({"a.py": s}), request(s)
        with patch.object(Callers, "index", side_effect=ValueError("unexpected")):
            with self.assertRaisesRegex(ValueError, "unexpected"):
                view.decide(item)
        view._ensure_callers().max_work = 1
        self.assertEqual(view.decide(item).reason, Reason.EXHAUSTED)
        chain = ["def f0(v): return draw(v)"]
        chain += [f"def f{i}(v): return f{i-1}(v)" for i in range(1, 6)]
        src = BASE + "\n".join(chain)
        decision = Inspector({"a.py": src}).decide(request(src))
        self.assertEqual(decision.reason, Reason.EXHAUSTED, decision.diagnostics)
        self.assertFalse(rows(decision)["nodes"])

    def test_invalid_forms_and_detached_outputs(self):
        view, req = Inspector({"a.py": BASE}), request(BASE)
        for options in (dict(boundary="snapshot"), dict(SNAPSHOT, returns="parameters"),
                        dict(SNAPSHOT, selection="subtree"), dict(SNAPSHOT, choices="boolean-text"),
                        dict(boundary="function", choices="composed-text", selection="argument")):
            self.assertEqual(view.decide(replace(req, contract=options)).reason, Reason.INVALID_INPUT)
        a, b = view.decide_many([req, req])
        rows(a)["nodes"][0]["site"].clear()
        self.assertTrue(rows(b)["nodes"][0]["site"])
        self.assertEqual(b, view.decide(req))
