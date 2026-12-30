"""Check structural switch paths and direct label ownership on inert drawing text."""
import unittest

from evaluation.quality import switch_routes as oracle
from jstring.inspection import Inspector
from jstring.structure import enclosing
from jstring.switch_routes import describe


def _context(view, file, text, occurrence=0):
    data = text.encode()
    start = -1
    for _ in range(occurrence + 1):
        start = data.index(b"switch", start + 1)
    ev = view.evaluator
    node = ev.root_of(file).named_descendant_for_byte_range(start, start + 6)
    while node.parent and node.type not in {"switch_expression", "switch_statement", "expression_switch_statement",
                                            "type_switch_statement"}:
        node = node.parent
    return view._ensure_flow(), file, node, view._unit(enclosing(node), ev.language_of(file))


def _ask(file, text, occurrence=0):
    return describe(*_context(Inspector({file: text}), file, text, occurrence))


def _java(body):
    return "// 画布\nclass Canvas { int size(int n, boolean show) {\nswitch (n) {\n" + body + "\n} return n; } }"


def _span(text, site):
    start, end = (site["byteOffset"][k] for k in ("start", "end"))
    return text.encode()[start:end].decode()


class SwitchRoutesTest(unittest.TestCase):
    def assertDefaultOnly(self, row, expected):
        self.assertFalse(row["complete"])
        self.assertTrue(row["reasons"])
        self.assertEqual(row["groups"], [])
        self.assertIs(row["defaultComplete"], expected is not None)
        self.assertIs(row["hasDefault"], expected)

    def test_header_spans_and_explicit_empty_statements(self):
        text = _java("case 2: /* empty */\ncase /* 蓝 */ 3, 4: ;\ncase 5: {}\ndefault:")
        row = _ask("Canvas.java", text)
        self.assertTrue(row["complete"])
        self.assertTrue(row["defaultComplete"] and row["hasDefault"])
        groups = row["groups"]
        names = [g["labels"][0] for g in groups]
        self.assertTrue(all(isinstance(g["labels"], list) for g in groups))
        self.assertEqual([_span(text, h) for h in names], ["case 2", "case /* 蓝 */ 3, 4", "case 5", "default"])
        self.assertEqual([_span(text, v) for v in names[1]["values"]], ["3", "4"])
        self.assertEqual([h["line"] for h in names], [4, 5, 6, 7])
        self.assertEqual([g["empty"] for g in groups], [True, False, False, True])
        self.assertEqual([g["fallsThrough"] for g in groups], [None, True, True, False])

    def test_false_edge_witness_and_two_exits(self):
        text = _java("case 1: if (show) {break;} case 2: if(show){return 0;}else{break;} default: n=2;")
        f = "Canvas.java"
        ctx = _context(Inspector({f: text}), f, text)
        a, b, c = describe(*ctx)["groups"]
        self.assertTrue(a["fallsThrough"])
        self.assertEqual(a["blockPath"][0], a["entry"])
        self.assertEqual(a["blockPath"][-1], b["entry"])
        edges = ctx[-1].deep_cfg.describe(ctx[-2])["edges"]
        self.assertIn({"from": a["blockPath"][-2], "kind": "false", "to": b["entry"]}, edges)
        self.assertFalse(b["fallsThrough"] or c["fallsThrough"])
        self.assertEqual(b["blockPath"], [])

    def test_nested_switch_owns_its_default_and_break(self):
        text = _java("case 0: switch(n) { case 1: return 1; default: break; } case 2: return n;")
        outer, inner = (_ask("Canvas.java", text, i) for i in (0, 1))
        self.assertTrue(outer["complete"] and inner["complete"])
        self.assertFalse(outer["hasDefault"])
        self.assertTrue(inner["hasDefault"])
        self.assertTrue(outer["groups"][0]["fallsThrough"])
        self.assertFalse(inner["groups"][0]["fallsThrough"])
        closed = _ask("Canvas.java", text.replace("default: break;", "default: return n;"))
        self.assertFalse(closed["groups"][0]["fallsThrough"])

    def test_cycles_and_lexically_unreachable_tails(self):
        text = "function tone(n){switch(n){case 1: for(;;){continue;} case 2: break; n=2; default: return n;}}"
        for file in ("s.js", "s.ts", "s.tsx", "s.ets"):
            with self.subTest(file=file):
                row = _ask(file, text)
                self.assertTrue(row["complete"])
                self.assertFalse(any(g["fallsThrough"] for g in row["groups"]))
                changed = _ask(file, text.replace("continue;", "break;"))
                self.assertTrue(changed["groups"][0]["fallsThrough"])

    def test_go_explicit_and_implicit_transfers(self):
        text = ("package art\nfunc mark(n int) int {switch n {case 1,2: n=1; "
                "case 3: fallthrough; default: return n}; return n}")
        a, b, c = _ask("s.go", text)["groups"]
        self.assertEqual(_span(text, a["labels"][0]), "case 1,2")
        self.assertFalse(a["fallsThrough"])
        self.assertTrue(b["fallsThrough"])
        self.assertEqual(b["blockPath"][-1], c["entry"])
        self.assertFalse(c["fallsThrough"])
        self.assertDefaultOnly(_ask("s.go", text.replace("default: return n", "default: fallthrough")), True)

    def test_rule_statement_and_value_context_differ(self):
        row = _ask("Canvas.java", _java("case 1 -> n=3; default -> { n=1; }"))
        self.assertEqual([g["form"] for g in row["groups"]], ["arrow", "arrow"])
        self.assertFalse(any(g["fallsThrough"] for g in row["groups"]))
        value = "class Canvas {int d(int n){return switch(n){case 1 -> 2; default -> 0;};}}"
        self.assertDefaultOnly(_ask("Canvas.java", value), None)
        combined = "class Canvas {int d(Object n){switch(n){case null, default: return 1;}}}"
        self.assertDefaultOnly(_ask("Canvas.java", combined), True)

    def test_independent_default_when_routes_are_incomplete(self):
        self.assertDefaultOnly(_ask("Canvas.java", _java("case 1: n = shade();")), False)
        self.assertDefaultOnly(_ask("Canvas.java", _java("case 1: n = shade(); default: break;")), True)
        self.assertDefaultOnly(_ask("Canvas.java", _java("case 1: n=2; case 1: n=3;")), False)
        duplicate = "function mark(n){switch(n){case 1:n=2;case 1:break;}}"
        self.assertTrue(_ask("m.js", duplicate)["complete"])
        self.assertDefaultOnly(_ask("Canvas.java", _java("default: n=2; default: break;")), None)

    def test_native_controls(self):
        for f in ("s.c", "s.cpp"):
            with self.subTest(file=f):
                ordinary = "int draw(int n){switch(n){case 3: n=1; default: break;}return n;}"
                self.assertTrue(_ask(f, ordinary)["groups"][0]["fallsThrough"])
                indirect = ordinary.replace("n=1; default: break;", "if(n){ default: break; }")
                self.assertDefaultOnly(_ask(f, indirect), None)
                directive = ordinary.replace("switch", "\n#define RED 2\nswitch")
                self.assertDefaultOnly(_ask(f, directive), None)
        for stmt in ("if constexpr (true) { break; }", "{ Shade shade; }"):
            self.assertDefaultOnly(_ask("s.cpp", ordinary.replace("n=1;", stmt)), True)

    def test_snapshot_and_evidence_isolation(self):
        source = _java("case 1: n=2; default: break;")
        file = "Canvas.java"
        view = Inspector({file: source})
        args = _context(view, file, source)
        answer = describe(*args)
        answer["groups"][0]["labels"][0]["byteOffset"].clear()
        answer["groups"][0]["blockPath"].clear()
        self.assertEqual(describe(*args), _ask(file, source))
        changed = view.updated({file: source.replace("n=2;", "break;")})
        self.assertDefaultOnly(describe(changed._ensure_flow(), *args[1:]), None)
        self.assertDefaultOnly(describe(args[0], file, None, args[-1]), None)

    def test_budget_boundary(self):
        for count in (64, 65, 129):
            row = _ask("Canvas.java", _java("".join(f"case {i}:break;" for i in range(count))))
            if count == 64:
                self.assertTrue(row["complete"])
                self.assertEqual(len(row["groups"]), count)
            else:
                self.assertDefaultOnly(row, False if count == 65 else None)

    def test_independent_ledger_and_counter_separation(self):
        data = oracle.register()
        self.assertEqual(data["inventory"]["cases"], 216)
        prior = oracle.replay(data, "old")
        result = oracle.replay(data, "typed", prior=prior)
        self.assertEqual([k for k, r in result["cases"].items() if not r["ok"]], [])
        self.assertEqual(result["counts"]["defaultFactExact"], 216)
        self.assertEqual(result["counts"]["defaultExact"], 32)
        self.assertEqual(result["counts"]["completeExact"], 167)
        self.assertEqual(result["counts"]["unknownExact"], 17)
