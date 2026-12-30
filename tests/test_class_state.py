"""Direct Java declaration, access and local binding checks. No Java execution."""
import json
import unittest

from evaluation.quality import class_state as oracle
from jstring.class_state import describe
from jstring.inspection import Inspector
from jstring.structure import enclosing


_FILE = "Board.java"


def _snapshot(members):
    source = "// 方格\nclass Board {\n" + members + "\n}"
    return source, Inspector({_FILE: source})


def _select(view, index=None, *, name=False):
    root = view.evaluator.root_of(_FILE)
    target = next(c for c in root.named_children if c.type == "class_declaration")
    if index is not None:
        target = [c for c in target.child_by_field_name("body").named_children
                  if c.type == "method_declaration"][index]
    if name:
        target = target.child_by_field_name("name")
    return target, view._unit(enclosing(target), "java")


def _query(view, index=None, *, name=False):
    return describe(view._ensure_flow(), _FILE, *_select(view, index, name=name))


def _token(source, site):
    span = site["byteOffset"]
    return source.encode()[span["start"]:span["end"]].decode()


class ClassStateTest(unittest.TestCase):
    def assertUnknown(self, answer):
        self.assertFalse(answer["complete"])
        self.assertEqual(answer["status"], "unknown")
        self.assertTrue(answer["reasons"])
        self.assertEqual((answer["fields"], answer["methods"]), ([], []))
        self.assertIsNone(answer["declaration"])

    def test_initializer_is_separate_and_only_methods_in_scope_contribute(self):
        source, view = _snapshot(
            "private static int radius = 17, lineWidth;\n"
            "private final boolean colored = true;\n"
            "static int zoom() { return radius; }\n"
            "void outline() { lineWidth = Board.radius + 1; }")
        full, part = _query(view, name=True), _query(view, 0)
        self.assertTrue(full["complete"] and part["complete"])
        self.assertEqual([_token(source, f["declaration"]) for f in full["fields"]],
                         ["radius", "lineWidth", "colored"])
        self.assertEqual(_token(source, full["fields"][0]["initializer"]), "17")
        self.assertIsNone(full["fields"][1]["initializer"])
        self.assertEqual([(f["reads"], f["writes"]) for f in full["fields"]], [(2, 0), (0, 1), (0, 0)])
        self.assertEqual([(f["reads"], f["writes"]) for f in part["fields"]], [(1, 0), (0, 0), (0, 0)])
        self.assertEqual(part["methods"], full["methods"][:1])
        for name in ("Board", "radius", "lineWidth", "colored", "zoom", "outline"):
            self.assertNotIn(name, json.dumps(full))

    def test_before_and_after_local_scope(self):
        source, view = _snapshot(
            "static int top; void jump() { top = 1; { top++; int top = Board.top;\n"
            "top *= 2; Board.top = top; } ++top; }")
        row = _query(view, 0, name=True)["methods"][0]
        self.assertEqual([(e["receiver"], e["mode"]) for e in row["accesses"]],
                         [("simple", "write"), ("simple", "read-write"), ("type", "read"),
                          ("type", "write"), ("simple", "read-write")])
        local, = row["shadowed"]
        self.assertEqual(local["origin"], "local")
        self.assertEqual([a["mode"] for a in local["accesses"]], ["read-write", "read"])
        for site in row["accesses"] + local["accesses"]:
            self.assertEqual(_token(source, site), "top")
            self.assertEqual(site["line"], 1 + source.encode().count(b"\n", 0, site["byteOffset"]["start"]))

    def test_parameter_and_type_qualifiers_have_distinct_roles(self):
        _, view = _snapshot(
            "static volatile boolean flag; boolean base;\n"
            "boolean flip(boolean flag) { this.flag ^= flag; return flag && this.base; }\n"
            "int flip(int base) { return Board.flag ? base : 0; }")
        answer = _query(view)
        self.assertTrue(answer["complete"])
        self.assertTrue(answer["fields"][0]["volatile"])
        a, b = answer["methods"]
        self.assertEqual([e["field"] for e in a["accesses"]], [0, 1])
        self.assertEqual([e["receiver"] for e in a["accesses"]], ["this", "this"])
        self.assertEqual(b["accesses"][0]["receiver"], "type")
        self.assertEqual([m["shadowed"][0]["field"] for m in (a, b)], [0, 1])
        self.assertEqual([len(m["shadowed"][0]["accesses"]) for m in (a, b)], [2, 1])

    def test_read_write_occurrences_are_lexical(self):
        _, view = _snapshot(
            "static int step;\n"
            "int advance(boolean active) { if (false && ++step > 0) { --step; }\n"
            "return active ? (step = step + 1) : step++; }")
        result = _query(view)
        self.assertTrue(result["assumptions"])
        self.assertEqual([a["mode"] for a in result["methods"][0]["accesses"]],
                         ["read-write", "read-write", "write", "read", "read-write"])
        self.assertEqual((result["fields"][0]["reads"], result["fields"][0]["writes"]), (4, 4))

    def test_qualifier_obscuring_and_unsupported_bodies(self):
        for decl in (
            "int Board = 2; return Board.x;",
            "return this.x;",
            "return Other.x;",
            "return x + absent;",
            "return x + extra();",
            "int x = x; return x;",
            "int x = 1; { int x = 0; } return x;",
            "int y; return x;",
            "return x || false;",
        ):
            with self.subTest(decl=decl):
                _, view = _snapshot("static int x; static int draw() { " + decl + " }")
                self.assertUnknown(_query(view))
                self.assertUnknown(_query(view, 0))
        _, view = _snapshot("static int x; int draw() { int x = Board.x; int Board = 0; return x; }")
        self.assertEqual(_query(view)["fields"][0]["reads"], 1)

    def test_incomplete_projection_is_not_a_partial_report(self):
        _, view = _snapshot("static int y; int read() { return y; } int via() { return read(); }")
        self.assertUnknown(_query(view))
        self.assertUnknown(_query(view, 1))
        self.assertEqual(_query(view, 0)["fields"][0]["reads"], 1)
        for member in ("static int size; static int size;", "static int length = offset;",
                       "int inner() { return 2; } class More {}", "static final int r;",
                       "int b[];", "volatile final boolean visible = true;",
                       "static final int height = 3; void shift() { height++; }"):
            with self.subTest(member=member):
                self.assertUnknown(_query(_snapshot(member)[1]))

    def test_snapshot_membership_and_independent_evidence(self):
        source, first = _snapshot("int x; int read() { return x; }")
        second = Inspector({_FILE: source})
        self.assertUnknown(describe(first._ensure_flow(), _FILE, *_select(second)))
        self.assertUnknown(describe(first._ensure_flow(), _FILE, _select(first, 0)[0], _select(first)[1]))
        self.assertUnknown(describe(first._ensure_flow(), _FILE, None, None))
        self.assertUnknown(_query(Inspector({_FILE: source, "Other.java": "class Other {}"})))
        answer = _query(first)
        answer["methods"][0]["accesses"][0]["field"] = 8
        answer["fields"][0]["declaration"]["byteOffset"].clear()
        self.assertEqual(_query(first), _query(second))

    def test_boundaries_include_shadow_accesses(self):
        _, view = _snapshot("int k; void line(int k) {" + " k++;" * 96 + " }")
        self.assertTrue(_query(view)["complete"])
        _, view = _snapshot("int k; void line(int k) {" + " k++;" * 96 + " this.k++; }")
        self.assertUnknown(_query(view))
        self.assertIn("budget", _query(view)["reasons"][0])

    def test_registered_direct_replay(self):
        frozen = oracle.register()
        self.assertEqual(frozen["inventory"]["cases"], 96)
        data = oracle.replay(frozen, "typed")
        self.assertEqual([k for k, v in data["cases"].items() if not v["ok"]], [])
        self.assertEqual(data["counts"]["frontendRefused"], 2)
        self.assertEqual(data["counts"]["ordinaryEdgeTP"], 81)
