"""Direct, bounded unit probes for Java guard effects. All source is inert text."""

from __future__ import annotations

from copy import deepcopy
from itertools import product
import unittest

from jstring import Inspector
from jstring.guard_effects import describe
from jstring.structure import enclosing

FILE = "Canvas.java"


def _query(body, *, params="boolean flag", ret="int", select=None):
    method = f"static {ret} tiles({params}) {{ {body} }}"
    text = "class Canvas {\n// 紙の色\n" + method + "\n}"
    view = Inspector({FILE: text})
    needle = (select or method).encode()
    start = text.encode().index(needle)
    node = view.evaluator.exact_node(FILE, start, start + len(needle))
    assert node is not None
    u = view._unit(enclosing(node), "java")
    flow = view._ensure_flow()
    return view, (flow, FILE, node, u)


def _fact(body, **opts):
    _, args = _query(body, **opts)
    return describe(*args)


class GuardEffectsTest(unittest.TestCase):
    def test_saved_left_and_utf8_evidence(self):
        body = "int dots = 6; if ((dots -= (dots = 4)) == 2) return dots; return 0;"
        view, args = _query(body, params="")
        result = describe(*args)
        self.assertEqual(result["values"], [2])
        events = result["rows"][0]["events"]
        self.assertEqual([e["kind"] for e in events], ["init", "write", "write", "branch"])
        self.assertEqual([e["value"] for e in events], [6, 4, 2, True])
        self.assertEqual((events[2]["before"], events[2]["savedLeft"]), (4, 6))
        for e in events[:3]:
            pos = e["declaration"]["byteOffset"]
            self.assertEqual(view.evaluator._data[FILE][pos["start"] : pos["end"]], b"dots")
        self.assertEqual(events[-1]["line"], 3)

    def test_ordinary_boolean_product(self):
        # Compute expected rows from a closed formula, without evaluating source text.
        for op in ("&&", "||"):
            body = (
                "int dots = 3; if (left " + op + " ((top = !top) == right && dots++ < 4))"
                " { dots += 6; } return dots + (top ? 10 : 0);"
            )
            r = _fact(body, params="boolean left, boolean top, boolean right")
            self.assertEqual(r["normal"], 8)
            for row, initial in zip(r["rows"], product((False, True), repeat=3)):
                left, top, right = initial
                visits = left if op == "&&" else not left
                inc = visits and top != right
                branch = inc or (op == "||" and left)
                expected = 3 + int(inc) + 6 * branch + 10 * (top != visits)
                self.assertEqual(row["inputs"], list(initial))
                self.assertEqual(row["value"], expected)
                self.assertEqual(row["returnSite"]["value"], expected)
                self.assertEqual([e["value"] for e in row["events"] if e["kind"] == "branch"], [branch])

    def test_left_associative_decisions(self):
        r = _fact("int n = 1; if (flag || !flag || ++n < 2) return n; return 3;", select="++n")
        self.assertFalse(r["complete"])
        self.assertEqual((r["unreached"], r["abrupt"], r["values"]), (2, 0, []))
        for row in r["rows"]:
            flow = [e for e in row["events"] if e["kind"] == "logic"]
            self.assertEqual([e["rightEvaluated"] for e in flow], [not row["inputs"][0], False])
            self.assertNotIn("write", [e["kind"] for e in row["events"]])

    def test_normal_observation_precedes_failure(self):
        body = "int rows = 2; if (flag || (rows += 5 / (rows -= 2)) > 1) return 6; return 0;"
        outer = _fact(body)
        self.assertEqual((outer["values"], outer["abrupt"], outer["failures"]), ([6], 1, 1))
        inner = _fact(body, select="rows -= 2")
        self.assertEqual((inner["values"], inner["abrupt"], inner["failures"]), ([0], 0, 1))
        first = inner["rows"][0]
        self.assertEqual(
            (first["status"], first["termination"], first["returnSite"]), ("normal", "zero-divisor", None)
        )
        self.assertEqual([e["kind"] for e in first["events"]], ["init", "logic", "write", "error"])
        self.assertEqual(inner["rows"][1]["status"], "unreached")
        failed = _fact(body, select="5 / (rows -= 2)")
        self.assertFalse(failed["complete"])
        self.assertEqual((failed["abrupt"], failed["unreached"]), (1, 1))

    def test_int_wrap_and_compound_division(self):
        r = _fact("int n = 2147483647; if (++n < 0) return n / -1; return n;", params="")
        self.assertEqual(r["values"], [-2147483648])
        r = _fact("int n = -11; if ((n /= 3) != -3) return 0; return n % 2;", params="")
        self.assertEqual(r["values"], [-1])

    def test_choice_does_not_change_shared_graph_or_original_answer(self):
        v, args = _query("int n = 7; if ((flag ? n++ : --n) > 6) return n; return n + 8;")
        _, _, node, u = args
        old = deepcopy(v.at(FILE, *node.byte_range, facts="inferred_constraints"))
        graph = deepcopy(u.cfg.describe(node))
        r = describe(*args)
        self.assertEqual(r["values"], [8, 14])
        r["rows"][0]["events"].clear()
        self.assertTrue(describe(*args)["rows"][0]["events"])
        self.assertEqual(graph, u.cfg.describe(node))
        self.assertEqual(old, v.at(FILE, *node.byte_range, facts="inferred_constraints"))

    def test_invalid_shape_and_shadowing(self):
        for body in (
            "int n = 1; if (flag) ++n; return n;",
            "int n; if (flag && ++n > 2) return n; return 0;",
            "boolean b = b; if (flag = b) return 1; return 0;",
            "int n = 3; if (flag = false) { int n = 4; return n; } return n;",
            "if (true || (flag = missing())) return 1; return 2;",
            "if (flag = false) return 4;",
            "if (flag = false) return 2; return 0; return 3;",
            "if (flag = 4) return 1; return 0;",
        ):
            with self.subTest(body=body):
                r = _fact(body)
                self.assertFalse(r["complete"])
                self.assertTrue(r["reasons"])
                self.assertEqual(r["rows"], [])

    def test_foreign_snapshot_and_missing_node(self):
        _, a = _query("if (flag = true) return 2; return 4;")
        _, b = _query("if (flag = true) return 7; return 5;")
        self.assertFalse(describe(b[0], *a[1:])["complete"])
        self.assertFalse(describe(a[0], FILE, None, None)["complete"])
        self.assertEqual(describe(*a)["values"], [2])
        self.assertEqual(describe(*b)["values"], [7])

    def test_budget_cannot_publish_partial_rows(self):
        _, args = _query("boolean alt = !flag; if (flag = alt) return 1; return 0;")
        r = describe(*args)
        self.assertEqual((r["normal"], r["inputs"]), (2, 2))
        self.assertEqual(describe(*args, max_work=r["work"]), r)
        for opts in (
            dict(max_work=r["work"] - 1),
            dict(max_work=0),
            dict(max_work=32769),
            dict(max_inputs=True),
            dict(max_inputs=1),
            dict(max_evidence=2),
        ):
            stopped = describe(*args, **opts)
            self.assertFalse(stopped["complete"])
            self.assertEqual((stopped["rows"], stopped["values"], stopped["interval"]), ([], [], None))
            self.assertIsNone(stopped["storageType"])

    def test_structural_caps(self):
        tail = "if (flag = false) return n; return n + 1;"
        for prefix, reason in (("n++; " * 62, "block"), ("n += flag ? 1 : 2; " * 48, "evidence")):
            r = _fact("int n = 0; " + prefix + tail)
            self.assertFalse(r["complete"])
            self.assertIn(reason, r["reasons"][0])


if __name__ == "__main__":
    unittest.main()
