"""Block observation is separate from expression evaluation and syntax reachability."""
import json
import unittest
from unittest.mock import patch

from jstring import Inspector
from jstring.review import review
from jstring.review_context import context_pages
from jstring.state_expressions import Interpreter

CASES = {
    "A.java": "class A { int f() { if (false) { return 23; } return 7; } }",
    "a.js": "function f() { if (false) { return 23; } return 7; }",
    "a.ts": "function f(): number { if (false) { return 23; } return 7; }",
    "a.tsx": "function f(): number { if (false) { return 23; } return 7; }",
    "a.ets": "function f(): number { if (false) { return 23; } return 7; }",
    "a.py": "def f():\n    if False:\n        return 23\n    return 7\n",
    "a.go": "package a\nfunc f() int { if false { return 23 }; return 7 }\n",
    "a.c": "int f(void) { if (0) { return 23; } return 7; }",
    "a.cpp": "int f() { if (false) { return 23; } return 7; }",
    "a.rs": "fn f() -> i32 { if false { return 23; } return 7; }",
}


def point(file, source, token, facts="reachability", view=None):
    position = source.encode().index(token.encode())
    inspector = view or Inspector({file: source})
    return inspector.at(file, position, position + len(token.encode()), facts=facts)["facts"]


class ReachabilityTests(unittest.TestCase):
    def test_statement_graph_and_condition_pruning_are_distinct(self):
        for path, source in CASES.items():
            with self.subTest(path=path):
                view = Inspector({path: source})
                self.assertTrue(point(path, source, "23", "control", view)["control"]["reachable"])
                self.assertIsNone(view._dataflow)
                row = point(path, source, "23", "reachability,ir,state", view)
                result = row["reachability"]
                self.assertTrue(result["complete"], result)
                self.assertIs(result["mayReach"], False)
                self.assertIs(result["expressionObserved"], False)
                self.assertFalse(row["state"]["complete"])
                self.assertEqual(result["selectedBlocks"], row["ir"]["selectedBlocks"])
                self.assertEqual(result["excludedBlocks"], result["selectedBlocks"])
                self.assertEqual(result["reachedBlocks"], [])
                evidence, = result["evidence"]
                self.assertEqual((evidence["file"], evidence["role"], evidence["excludedArm"]),
                                 (path, "guard", "true"))
                active = point(path, source, "7", view=view)["reachability"]
                self.assertTrue(active["mayReach"])
                self.assertTrue(active["expressionObserved"])
                self.assertEqual(active["reachedBlocks"], active["selectedBlocks"])
                self.assertEqual(active["excludedBlocks"], [])

    def test_no_scalar_value_is_not_a_dead_block(self):
        for body, token, seen in [
            ("return False and paint()", "paint()", False),
            ("return unknown()", "unknown()", True),
            ("if flag:\n        return 3", "3", True),
            ("while True:\n        break", "break", False),
            ("return", "return", False),
        ]:
            with self.subTest(body=body):
                row = point("a.py", "def choose(flag):\n    " + body, token)["reachability"]
                self.assertIs(row["mayReach"], True)
                self.assertIs(row["expressionObserved"], seen)
        row = point("a.py", "def f():\n    return 1\n    return 2", "2")["reachability"]
        self.assertFalse(row["mayReach"])
        self.assertEqual(row["evidence"], [])

    def test_missing_blocks_and_unsupported_control_have_no_decision(self):
        for file, source, token in [
            ("a.py", "def draw(size):\n    return size", "size"),
            ("a.py", "def rows(seq):\n    yield 7\n    return 3", "3"),
            ("a.sql", "SELECT 42;", "42"),
        ]:
            with self.subTest(source=source):
                record = point(file, source, token, "reachability,state")
                fact = record["reachability"]
                self.assertFalse(fact["complete"], fact)
                self.assertTrue(fact["reasons"])
                self.assertIsNone(fact.get("mayReach"))
                if file == "a.sql":
                    self.assertEqual(record["state"]["value"], 42)

    def test_finally_copies_are_joined_and_partial_exclusion_is_visible(self):
        source = ("def choose():\n    try:\n        if False:\n            return 9\n"
                  "    finally:\n        paint()\n    return 2\n")
        row = point("a.py", source, "paint()", "reachability,ir")
        fact = row["reachability"]
        self.assertEqual(fact["selectedBlocks"], sorted(row["ir"]["selectedBlocks"]))
        self.assertGreater(len(fact["selectedBlocks"]), 1)
        self.assertTrue(fact["mayReach"])
        self.assertTrue(fact["excludedBlocks"])
        self.assertTrue(fact["reachedBlocks"])
        self.assertEqual(sorted(fact["excludedBlocks"] + fact["reachedBlocks"]), fact["selectedBlocks"])
        self.assertEqual(fact["evidence"][0]["line"], 3)

    def test_same_class_constants_refine_either_comparison_side(self):
        prefix = "class Panel { static final int INSET = 4; int draw(int x) { "
        for guard in ("x > INSET && x < 2", "!(INSET >= x) && x < 2", "INSET < x && x <= 4"):
            with self.subTest(guard=guard):
                source = prefix + "if (" + guard + ") return 9; return 1; }}"
                fact = point("Panel.java", source, "9")["reachability"]
                self.assertIs(fact["mayReach"], False)
                self.assertIn("field", {step["role"] for step in fact["evidence"]})
                for other in (source.replace("static final", "static"),
                              source.replace("draw(int x)", "draw(int x, int INSET)")):
                    self.assertIs(point("Panel.java", other, "9")["reachability"]["mayReach"], True)
        source = prefix + "if (INSET < x) return x; return 1; }}"
        p = source.index("return x") + len("return ")
        fact = Inspector({"Panel.java": source}).at("Panel.java", p, p+1, facts="constraints")
        self.assertEqual(fact["facts"]["constraints"]["interval"]["lower"], 5)

    def test_derived_constraints_remain_valid_in_callee(self):
        source = """class Panel {
            static final int LIMIT = 5;
            static int inset(int width) {
                if (width > LIMIT) {
                    if (width < 3) return 100;
                }
                return 6;
            }
            int draw(int size) { return inset(size); }
        }"""
        row = point("Panel.java", source, "inset(size)", "state,reachability")
        self.assertEqual(row["state"]["value"], 6)
        self.assertTrue(row["reachability"]["mayReach"])

    def test_budget_failure_cannot_turn_into_unreachability(self):
        source = "def draw():\n    w=3\n    first=w+4\n" + "    paint()\n"*80 + "    return first+2"
        for order in (("w+4", "first+2"), ("first+2", "w+4")):
            with self.subTest(order=order):
                view = Inspector({"a.py": source})
                rows = {s: point("a.py", source, s, view=view)["reachability"] for s in order}
                self.assertTrue(rows["w+4"]["mayReach"])
                self.assertFalse(rows["first+2"]["complete"])
                self.assertIsNone(rows["first+2"]["mayReach"])
                self.assertIn("data-flow call limit exceeded", rows["first+2"]["reasons"])

    def test_queries_share_only_the_closed_predecessor_region(self):
        source = "def choose(x):\n    if x:\n        return 21\n    return 42"
        view = Inspector({"a.py": source})
        first = point("a.py", source, "21", "state", view)
        self.assertEqual(first["state"]["value"], 21)
        with patch.object(Interpreter, "transfer", side_effect=AssertionError):
            self.assertTrue(point("a.py", source, "21", view=view)["reachability"]["mayReach"])
        a = point("a.py", source, "42", "reachability,state", view)
        self.assertEqual(a, point("a.py", source, "42", "reachability,state"))
        loop = ("def choose(flag):\n    n = 0\n    while flag:\n        n = 1\n"
                "        flag = False\n    if n == 1:\n        return 33\n    return 17")
        for order in (("33", "17"), ("17", "33")):
            view = Inspector({"b.py": loop})
            for token in order:
                hot = point("b.py", loop, token, view=view)
                self.assertEqual(hot, point("b.py", loop, token))
                self.assertTrue(hot["reachability"]["mayReach"])

    def test_unit_summary_tracks_callees_without_disclosing_values(self):
        before = {"A.java": b"class A { int f(){ if (B.show()) return 932771; return 2; }}",
                  "B.java": b"class B { static boolean show(){return false;} }"}
        after = {**before, "B.java": before["B.java"].replace(b"false", b"true")}
        report = review(before, after, facts="reachability")
        item, = [i for i in report["items"] if i["file"] == "A.java"]
        self.assertEqual(item["status"], "impacted")
        self.assertTrue(item["needsReview"])
        self.assertIn("reachability-changed", item["reasons"])
        a, b = [item[s]["facts"]["reachability"] for s in ("before", "after")]
        self.assertEqual((a["scope"], b["scope"]), ("unit", "unit"))
        self.assertNotIn("mayReach", a)
        self.assertNotEqual(a["excludedBlocks"], b["excludedBlocks"])
        self.assertIn(("B.java", "callee"), {(s["file"], s["role"]) for s in a["evidence"]})
        page = next(context_pages(report))
        self.assertNotIn(b"932771", page)
        brief, = [i for i in json.loads(page)["items"] if i["file"] == "A.java"]
        self.assertEqual(brief["after"]["facts"]["reachability"]["excludedBlocks"], 1)
        self.assertEqual(brief["after"]["facts"]["reachability"]["reachedBlocks"], 2)
        old = Inspector(before)
        new = old.updated(after)
        p = before["A.java"].index(b"932771")
        def selected(snapshot):
            return snapshot.at("A.java", p, p+6, facts="reachability")["facts"]["reachability"]
        self.assertFalse(selected(old)["mayReach"])
        self.assertTrue(selected(new)["mayReach"])
        self.assertEqual(selected(new), selected(Inspector(after)))
        self.assertFalse(selected(old)["mayReach"])
