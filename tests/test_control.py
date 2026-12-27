"""Synthetic UI functions, parsed as source only."""
import json
import unittest

from tree_sitter import Parser

from jstring.control import ControlFlow
from jstring.languages import grammar


def graph(lang, source, *, root=False):
    unit = Parser(grammar(lang)).parse(source.encode()).root_node
    if unit.has_error:
        raise AssertionError(unit)
    if not root:
        pending = [unit]
        while pending:
            unit = pending.pop()
            if unit.type in {"method_declaration", "method_definition", "function_definition",
                             "function_declaration", "function_item"}:
                break
            pending.extend(reversed(unit.named_children))
        else:
            raise AssertionError("missing function")
    return ControlFlow(unit, lang)


def at(flow, marker):
    unit = flow.unit
    needle = marker.encode()
    start = unit.start_byte + unit.text.index(needle)
    node = unit.named_descendant_for_byte_range(start, start + len(needle))
    return flow.describe(node)


def outgoing(report, src):
    return {(e["kind"], e["to"]) for e in report["edges"] if e["from"] == src}


class ControlTests(unittest.TestCase):
    def test_conditional_return_and_merge_in_each_grammar(self):
        body = 'if (compact) { return; } else { caption("首页"); } footer();'
        for lang, source in [
            ("java", "class View { void render() { " + body + " } }"),
            ("javascript", "function render() { " + body + " }"),
            ("typescript", "function render(): void { " + body + " }"),
            ("tsx", "function render() { " + body + " }"),
            ("arkts", "struct View { build() { " + body.replace("caption", "Text") + " } }"),
            ("c", "void render() { " + body + " }"),
            ("cpp", "void render() { " + body + " }"),
            ("go", 'package ui\nfunc render() { if compact { return } else { caption("首页") }; footer() }'),
            ("rust", "fn render() { " + body.replace("(compact)", "compact") + " }"),
            ("python", 'def render():\n    if compact: return\n    else: caption("首页")\n    footer()'),
        ]:
            with self.subTest(lang=lang):
                flow = graph(lang, source)
                whole = flow.describe(flow.unit)
                item = at(flow, "首页")
                self.assertTrue(item["complete"], item["reasons"])
                self.assertEqual(item["complexity"], 2)
                self.assertIs(item["blocks"], whole["blocks"])
                self.assertIs(item["edges"], whole["edges"])
                self.assertNotIn("首页", json.dumps(item, ensure_ascii=False))
                test = at(flow, "compact")["selectedBlock"]
                ret = at(flow, "return")["selectedBlock"]
                label = item["selectedBlock"]
                end = at(flow, "footer")["selectedBlock"]
                self.assertEqual(item["branches"], [{"block": test, "arm": "false"}])
                self.assertTrue(item["reachable"])
                self.assertEqual(outgoing(item, 0), {("next", test)})
                self.assertEqual(outgoing(item, test), {("true", ret), ("false", label)})
                self.assertEqual(outgoing(item, ret), {("return", 1)})
                self.assertEqual(outgoing(item, label), {("next", end)})
                span = item["blocks"][label]["byteOffset"]
                self.assertIn("首页".encode(), source.encode()[span["start"]:span["end"]])
                for block, offset in enumerate(flow.unit.byte_range):
                    self.assertEqual(item["blocks"][block]["byteOffset"], {"start": offset, "end": offset})

    def test_elif_chain_has_no_fallthrough_after_return_and_raise(self):
        flow = graph("python", '''def render():
    if small: return "One"
    elif medium: return "Two"
    elif large: return "Three"
    else: raise ValueError()
    footer()
''')
        item = at(flow, "Three")
        self.assertEqual(item["complexity"], 4)
        self.assertEqual([b["arm"] for b in item["branches"]], ["false", "false", "true"])
        self.assertEqual(outgoing(item, at(flow, "raise")["selectedBlock"]), {("throw", 1)})
        self.assertFalse(at(flow, "footer")["reachable"])
        self.assertEqual(item["blocks"][item["selectedBlock"]]["line"], 4)

    def test_for_continue_visits_update_break_bypasses_update(self):
        flow = graph("java", """class View { void render() {
            for (int i=0; i<limit; i++) {
                if (hidden) continue;
                if (done) break;
                caption(i);
            }
            footer();
        } }""")
        report = flow.describe(flow.unit)
        self.assertEqual(report["complexity"], 4)
        def block(token):
            return at(flow, token)["selectedBlock"]
        self.assertEqual(outgoing(report, block("continue")), {("continue", block("i++"))})
        self.assertEqual(outgoing(report, block("break")), {("break", block("footer"))})
        self.assertEqual(outgoing(report, block("i++")), {("back", block("limit"))})
        self.assertEqual(outgoing(report, block("caption")), {("next", block("i++"))})

    def test_iterable_computed_once_then_bind_on_success(self):
        for lang, src in [
            ("go", "package ui\nfunc render() {for _, title := range tabs { caption(title) }}"),
            ("rust", "fn render() { for title in tabs { caption(title); } }"),
            ("javascript", "function render() { for (const title of tabs) caption(title); }"),
            ("cpp", "void render() { for (auto title : tabs) caption(title); }"),
            ("java", "class View { void render() {for (String title : tabs) caption(title);} }"),
            ("python", "def render():\n    for title in tabs: caption(title)"),
        ]:
            with self.subTest(lang=lang):
                flow = graph(lang, src)
                report = at(flow, "caption")
                self.assertTrue(report["complete"], report["reasons"])
                ids = {b["kind"]: b["id"] for b in report["blocks"]}
                self.assertEqual(at(flow, "tabs")["selectedBlock"], ids["init"])
                self.assertEqual(at(flow, "title")["selectedBlock"], ids["bind"])
                self.assertEqual(outgoing(report, ids["init"]), {("next", ids["loop"])})
                self.assertEqual(outgoing(report, ids["loop"]), {("true", ids["bind"]), ("false", 1)})
                self.assertEqual(outgoing(report, report["selectedBlock"]), {("back", ids["loop"])})

    def test_while_else_break_and_do_first(self):
        flow = graph("python", """def render():
    while active:
        if done: break
    else:
        caption("Empty")
    footer()
""")
        item = at(flow, "Empty")
        test = at(flow, "active")["selectedBlock"]
        self.assertIn(("false", item["selectedBlock"]), outgoing(item, test))
        self.assertEqual(outgoing(item, at(flow, "break")["selectedBlock"]),
                         {("break", at(flow, "footer")["selectedBlock"])})
        flow = graph("c", "void render() { do { return; } while (active); footer(); }")
        self.assertTrue(at(flow, "return")["reachable"])
        self.assertFalse(at(flow, "active")["reachable"])
        self.assertFalse(at(flow, "footer")["reachable"])

    def test_no_exit_from_unconditional_loop(self):
        for lang, src in [
            ("javascript", "function render() { for (;;) continue; footer(); }"),
            ("go", "package ui\nfunc render(){ for { continue }; footer() }"),
            ("rust", "fn render(){ loop { continue; } footer(); }"),
        ]:
            with self.subTest(lang=lang):
                item = at(graph(lang, src), "footer")
                self.assertIs(item["reachable"], False)
                self.assertEqual(item["complexity"], 1)

    def test_rust_wrapper_and_return_expression_select_the_same_block(self):
        flow = graph("rust", "fn render() { if compact { return; } footer(); }")
        item = at(flow, "return;")
        self.assertEqual(item["selectedBlock"], at(flow, "return")["selectedBlock"])
        self.assertEqual(outgoing(item, item["selectedBlock"]), {("return", 1)})

    def test_inner_function_does_not_terminate_outer_file(self):
        flow = graph("python", "def render():\n    return 1\nfooter()\n", root=True)
        self.assertTrue(at(flow, "footer")["reachable"])
        self.assertIsNone(at(flow, "return")["selectedBlock"])

    def test_unmodeled_control_never_certifies_unreachable(self):
        for lang, src in [
            ("python", "try:\n    caption('Home')\nfinally:\n    footer()"),
            ("javascript", 'switch (menu) { case 1: caption("Home"); }'),
            ("rust", "fn render() { let label = if dark { return } else { 1 }; footer(); }"),
            ("sql", "SELECT 'Home';"),
        ]:
            with self.subTest(lang=lang):
                flow = graph(lang, src, root=lang != "rust")
                report = flow.describe(flow.unit)
                self.assertFalse(report["complete"])
                self.assertTrue(report["reasons"])
                self.assertTrue(all(b["reachable"] is None for b in report["blocks"]))

    def test_size_and_depth_limits(self):
        for source in ("caption()\n" * 270, "caption()\n" * 3000, "if (active) " * 80 + "caption()"):
            flow = graph("javascript", source, root=True)
            report = flow.describe(flow.unit)
            self.assertFalse(report["complete"])
            self.assertIn("limit", str(report["reasons"]))
            self.assertEqual(len(report["blocks"]), 2)
            self.assertEqual(report["edges"], [])
