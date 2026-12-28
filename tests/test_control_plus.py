"""Synthetic UI snippets parsed as source. No sample is executed."""
import json
import unittest

from jstring.control_plus import ExtendedGraph
from tests.test_control import at, graph, outgoing


def expanded(lang, source):
    return ExtendedGraph(graph(lang, source).unit, lang)


def block(flow, marker):
    return at(flow, marker)["selectedBlock"]


def ids(report, kind):
    return [b["id"] for b in report["blocks"] if b["kind"] == kind]


def target(report, src, kind):
    result, = [dst for label, dst in outgoing(report, src) if label == kind]
    return result


class SwitchTests(unittest.TestCase):
    def test_colon_labels_and_implicit_fallthrough(self):
        body = 'switch (tab) { case 1: paint(); case 2: break; default: return; } footer();'
        for lang, template in [
            ("java", "class View { void render(){ %s } }"),
            ("javascript", "function render(){ %s }"),
            ("typescript", "function render(): void { %s }"),
            ("tsx", "function render(){ %s }"),
            ("arkts", "struct View { build(){ %s } }"),
            ("c", "void render(){ %s }"),
            ("cpp", "void render(){ %s }"),
        ]:
            with self.subTest(lang=lang):
                old = graph(lang, template % body)
                self.assertFalse(old.describe(old.unit)["complete"])
                flow = ExtendedGraph(old.unit, lang)
                item = at(flow, "paint")
                self.assertTrue(item["complete"], item["reasons"])
                self.assertEqual(item["complexity"], 3)
                switch = block(flow, "tab")
                self.assertEqual(outgoing(item, switch), {
                    ("case", block(flow, "1")), ("case", block(flow, "2")),
                    ("default", block(flow, "default"))})
                self.assertEqual(item["branches"], [{"block": switch, "arm": "case"}])
                self.assertEqual(outgoing(item, block(flow, "paint")),
                                 {("fallthrough", block(flow, "2"))})
                self.assertEqual(outgoing(item, block(flow, "break")),
                                 {("break", block(flow, "footer"))})
                self.assertEqual(outgoing(item, block(flow, "return")), {("return", 1)})

    def test_java_rules_do_not_fall_through(self):
        flow = expanded("java", """class View { void render() {
            switch (tab) { case 1, 2 -> paint(); default -> { return; } }
            footer();
        }}""")
        item = at(flow, "paint")
        self.assertTrue(item["complete"], item["reasons"])
        self.assertEqual(outgoing(item, item["selectedBlock"]), {("next", block(flow, "footer"))})
        self.assertEqual(block(flow, "1"), block(flow, "2"))

    def test_switch_in_loop_uses_nearest_break_and_enclosing_continue(self):
        flow = expanded("javascript", """function render(){
            while (active) {
                switch (tab) { case 1: continue; case 2: break; }
                caption();
            }
        }""")
        item = at(flow, "caption")
        self.assertTrue(item["complete"])
        self.assertIn(("no-match", item["selectedBlock"]), outgoing(item, block(flow, "tab")))
        self.assertEqual(target(item, block(flow, "break"), "break"), item["selectedBlock"])
        self.assertEqual(target(item, block(flow, "continue"), "continue"), block(flow, "active"))

    def test_go_explicit_fallthrough_and_initializer(self):
        flow = expanded("go", """package ui
func render() {
    switch x := tab(); x {
    case 1,2: paint(); fallthrough
    case 3: caption()
    default: return
    }
    footer()
}""")
        item = at(flow, "caption")
        self.assertTrue(item["complete"], item["reasons"])
        self.assertEqual(ids(item, "init"), [block(flow, "tab")])
        self.assertEqual(target(item, block(flow, "fallthrough"), "fallthrough"), block(flow, "3"))
        self.assertEqual(outgoing(item, item["selectedBlock"]), {("next", block(flow, "footer"))})

    def test_dynamic_cases_are_ordered_and_fallthrough_skips_test(self):
        flow = expanded("javascript", """function render() {
            switch(tab) {
             case small(): paint();
             default: caption();
             case large(): return;
            }
            footer();
        }""")
        item = at(flow, "footer")
        self.assertTrue(item["complete"])
        self.assertFalse(item["reachable"])
        self.assertEqual(target(item, block(flow, "small"), "no-match"), block(flow, "large"))
        self.assertEqual(target(item, block(flow, "large"), "default"), block(flow, "default"))
        self.assertEqual(target(item, block(flow, "caption"), "fallthrough"), block(flow, "return"))
        self.assertEqual(target(item, block(flow, "paint"), "fallthrough"), block(flow, "caption"))


class ExceptionTests(unittest.TestCase):
    def test_handlers_are_possible_without_type_inference(self):
        for lang, source, catches_all in [
            ("java", "class V {void f(){try {throw e;} catch(Bad err){paint();}}}", False),
            ("cpp", "void f(){try {throw e;} catch(Bad err){paint();}}", False),
            ("cpp", "void f(){try {throw e;} catch(...){paint();}}", True),
            ("javascript", "function f(){try {throw e;} catch(err){paint();}}", True),
            ("typescript", "function f(){try {throw e;} catch(err){paint();}}", True),
            ("tsx", "function f(){try {throw e;} catch(err){paint();}}", True),
            ("arkts", "struct V {build(){try {throw e;} catch(err){paint();}}}", True),
            ("python", "def f():\n    try: raise Bad()\n    except Bad: paint()", False),
            ("python", "def f():\n    try: raise Bad()\n    except: paint()", True),
        ]:
            with self.subTest(lang=lang, catches_all=catches_all):
                flow = expanded(lang, source)
                item = at(flow, "paint")
                self.assertTrue(item["complete"], item["reasons"])
                self.assertTrue(item["reachable"])
                dispatch, = ids(item, "dispatch")
                transfer, = ids(item, "throw")
                self.assertEqual(outgoing(item, transfer), {("throw", dispatch)})
                self.assertEqual(target(item, dispatch, "catch"), ids(item, "catch")[0])
                self.assertEqual(("uncaught", 1) in outgoing(item, dispatch), not catches_all)
                self.assertNotIn(("exception", dispatch), outgoing(item, item["selectedBlock"]))

    def test_python_else_bypasses_handlers_and_all_exits_run_cleanup(self):
        flow = expanded("python", """def render():
    try:
        paint()
    except Bad:
        caption()
    else:
        footer()
    finally:
        clear()
    tail()
""")
        item = at(flow, "clear")
        self.assertTrue(item["complete"])
        dispatch, = ids(item, "dispatch")
        self.assertEqual(outgoing(item, block(flow, "paint")), {
            ("next", block(flow, "footer")), ("exception", dispatch)})
        unwind = target(item, dispatch, "uncaught")
        normal = target(item, block(flow, "caption"), "finally")
        self.assertNotEqual(normal, unwind)
        self.assertEqual(outgoing(item, block(flow, "footer")), {
            ("finally", normal), ("exception", unwind)})
        self.assertEqual(target(item, target(item, normal, "next"), "next"), block(flow, "tail"))
        self.assertEqual(target(item, target(item, unwind, "next"), "throw"), 1)
        self.assertEqual(len(item["selectedBlocks"]), 2)
        self.assertEqual(len({flow.block_nodes()[i] for i in item["selectedBlocks"]}), 1)

    def test_literal_return_and_unconditional_loop_do_not_raise(self):
        flow = expanded("javascript", """function render(){
            try { return "Home"; } catch(err) { paint(); }
            footer();
        }""")
        self.assertFalse(at(flow, "paint")["reachable"])
        self.assertFalse(at(flow, "footer")["reachable"])
        flow = expanded("javascript", "function f(){try{for (;;)continue;}finally{clear();}}")
        self.assertFalse(at(flow, "clear")["reachable"])
        flow = expanded("python", "def f(x):\n    try: return f'{x}'\n    except: paint()")
        self.assertTrue(at(flow, "paint")["reachable"])

    def test_return_and_finally_never_join_normal_continuation(self):
        flow = expanded("javascript", """function render() {
            try { if (small) return 7; paint(); }
            finally { clear(); }
            footer();
        }""")
        item = at(flow, "clear")
        self.assertTrue(item["complete"])
        ret = target(item, block(flow, "return"), "return")
        normal = target(item, block(flow, "paint"), "finally")
        self.assertNotEqual(normal, ret)
        self.assertEqual(item["blocks"][ret]["resume"], "return")
        self.assertEqual(target(item, target(item, ret, "next"), "return"), 1)
        self.assertEqual(target(item, target(item, normal, "next"), "next"), block(flow, "footer"))
        self.assertEqual(len(item["selectedBlocks"]), 3)

    def test_branch_at_end_of_cleanup_preserves_throw_and_override(self):
        flow = expanded("javascript", """function render(){
            try { throw err; } finally { if (compact) return; }
            footer();
        }""")
        item = at(flow, "compact")
        self.assertTrue(item["complete"])
        resume = target(item, item["selectedBlock"], "false")
        self.assertEqual(item["blocks"][resume]["kind"], "resume")
        self.assertEqual(outgoing(item, resume), {("throw", 1)})
        self.assertEqual(outgoing(item, block(flow, "return")), {("return", 1)})
        self.assertFalse(at(flow, "footer")["reachable"])

    def test_nested_cleanup_and_overriding_return(self):
        flow = expanded("javascript", """function render(){
            try { try { return; } finally { clear(); } }
            catch (err) { recover(); }
            finally { return 1; }
            footer();
        }""")
        item = at(flow, "footer")
        self.assertTrue(item["complete"])
        self.assertFalse(item["reachable"])
        dispatch, = ids(item, "dispatch")
        self.assertEqual(target(item, block(flow, "clear"), "exception"), dispatch)
        outer = target(item, block(flow, "clear"), "return")
        self.assertIn(target(item, outer, "next"), at(flow, "return 1")["selectedBlocks"])
        self.assertTrue(at(flow, "recover")["reachable"])

    def test_only_jumps_leaving_try_trigger_cleanup(self):
        flow = expanded("javascript", """function render() {
            while (active) {
                try { if (done) break; continue; } finally { clear(); }
                caption();
            }
            footer();
        }""")
        item = at(flow, "caption")
        self.assertTrue(item["complete"])
        self.assertFalse(item["reachable"])
        for kind, goal in [("break", "footer"), ("continue", "active")]:
            gate = target(item, block(flow, kind), kind)
            self.assertEqual(item["blocks"][gate]["kind"], "finally")
            self.assertEqual(target(item, target(item, gate, "next"), kind), block(flow, goal))
        other = expanded("javascript", """function f(){
            try { while (active) { break; } paint(); } finally { clear(); }
        }""")
        item = at(other, "break")
        self.assertEqual(target(item, item["selectedBlock"], "break"), block(other, "paint"))

    def test_unsupported_and_oversize_are_unknown(self):
        for lang, src in [
            ("go", "package ui\nfunc f(){switch x {case 1: fallthrough}}"),
            ("javascript", "function f(){switch(x){case 1: continue;}}"),
            ("java", "class V{int f(){return switch(x){case 1 -> 1; default -> 0;};}}"),
            ("java", "class V{void f(){try (View view = open()) { paint(); }}}"),
            ("python", "def f():\n    try: paint()\n    except* Bad: clear()"),
            ("javascript", "function f(){try{paint()}finally{" + "clear();" * 130 + "}}"),
        ]:
            with self.subTest(lang=lang):
                flow = expanded(lang, src)
                item = flow.with_dominance(flow.unit)
                self.assertFalse(item["complete"])
                self.assertTrue(item["reasons"])
                self.assertTrue(all(b["reachable"] is None for b in item["blocks"]))
                self.assertEqual(item["immediateDominators"], [])
                self.assertEqual(len(item["blocks"]), len(flow.block_nodes()))
                self.assertNotIn("clear", json.dumps(item))

    def test_expression_consumer_can_handle_ternary_without_leaking_reachability(self):
        flow = expanded("javascript", "function f(){try{return tab ? 1 : 2;}finally{clear();}}")
        item = flow.describe(flow.unit, handles_choices=True)
        self.assertTrue(item["complete"])
        self.assertIs(item["reachable"], True)
        normal = flow.describe(flow.unit)
        self.assertFalse(normal["complete"])
        self.assertIsNone(normal["reachable"])
        self.assertTrue(all(b["reachable"] is None for b in normal["blocks"]))
