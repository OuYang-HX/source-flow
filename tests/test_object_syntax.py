"""Tree-sitter only. No compilation or execution of the UI samples."""
import unittest

from tree_sitter import Parser

from jstring.languages import grammar
from jstring.object_syntax import Action, access, fresh, members, receiver, statement, unwrap


def instructions(lang, body):
    if lang == "java":
        text, block = "class Ui { void draw() {" + body + "} }", "block"
    elif lang == "python":
        text, block = "def draw():\n    " + body.replace("\n", "\n    "), "block"
    elif lang == "go":
        text, block = "package ui\nfunc draw() {\n" + body + "\n}\n", "statement_list"
    else:
        text, block = "function draw() {" + body + "}", "statement_block"
    root = Parser(grammar(lang)).parse(text.encode()).root_node
    if root.has_error:
        raise AssertionError(root)
    stack = [root]
    while stack:
        node = stack.pop()
        if node.type == block:
            return [c for c in node.named_children if not c.is_extra]
        stack.extend(node.named_children)
    raise AssertionError(root)


def actions(lang, body):
    return [a for node in instructions(lang, body) for a in statement(node, lang)]


class TestObjectSyntax(unittest.TestCase):
    def test_direct_references_and_receivers(self):
        for lang, init in [
            ("java", "Box panel = new Box(), copy = panel;"),
            ("python", "panel = {}; copy = panel;"),
            ("javascript", "var panel = {}, copy = panel;"),
            ("typescript", "let panel: Panel = {}; let copy = (panel as Panel);"),
            ("tsx", "const panel = {}; const copy = panel!;"),
            ("arkts", "let panel: Panel = {}; let copy = panel;"),
            ("go", "panel := &Panel{}; var copy = panel;"),
        ]:
            with self.subTest(lang=lang):
                body = init + " copy.width = 8; copy.width += 1; copy.reset(); paint(panel); return (panel)"
                if lang not in {"python", "go"}:
                    body += ";"
                items = actions(lang, body)
                self.assertEqual([a.kind for a in items], ["bind", "bind", "store", "store", "expr", "expr", "return"])
                panel, copy, write, update, method, call, result = items
                self.assertTrue(fresh(panel.value, lang))
                self.assertEqual(members(panel.value, lang), ())
                self.assertEqual(copy.target.type, "identifier")
                self.assertEqual(copy.value.text, b"panel")
                base, key = access(write.target, lang)
                self.assertEqual((base.text, key, write.value.text), (b"copy", "width", b"8"))
                self.assertFalse(write.compound)
                self.assertTrue(update.compound)
                self.assertEqual(update.value.text, b"1")
                self.assertEqual(receiver(method.value, lang).text, b"copy")
                self.assertIsNone(receiver(call.value, lang))
                self.assertEqual(result.value.text, b"panel")

    def test_literal_member_matches_read(self):
        for lang, src in [
            ("java", "Box[] tabs = new Box[]{left, right}; show(tabs[1]);"),
            ("java", "Box[] tabs = {left, right}; show(tabs[1]);"),
            ("javascript", "let tabs = {left, right}; show(tabs['right']);"),
            ("typescript", 'const tabs = {left: left, "right": right}; show(tabs.right);'),
            ("tsx", "let tabs = [left, /* spacing */ right,]; show(tabs[1]);"),
            ("arkts", "let tabs: Box[] = [left, right]; show(tabs[1]);"),
            ("python", "tabs = {'left': left, 'right': right}; show(tabs['right'])"),
            ("python", "tabs = [left, right]; show(tabs[1])"),
            ("go", 'tabs := map[string]int{"left": left, "right": right}; show(tabs["right"])'),
            ("go", "tabs := []int{left, right}; show(tabs[1])"),
            ("go", "tabs := &Tabs{Left: left, Right: right}; show(tabs.Right)"),
            ("go", "tabs := &ui.Tabs[int]{Left: left, Right: right}; show(tabs.Right)"),
        ]:
            with self.subTest(lang=lang, src=src):
                create, show = actions(lang, src)
                init = dict(members(create.value, lang))
                self.assertEqual(len(init), 2)
                read = show.value.child_by_field_name("arguments").named_child(0)
                base, key = access(read, lang)
                self.assertEqual((base.text, init[key].text), (b"tabs", b"right"))

    def test_key_spaces_and_dynamic_indices(self):
        items = actions("python", "tabs.width; tabs['width']; tabs[0]; tabs['0']; tabs[i]; tabs[0,]; tabs[0,1]")
        keys = [access(a.value, "python")[1] for a in items]
        self.assertEqual(len(set(keys[:4])), 4)
        self.assertEqual(keys[4:], [None] * 3)
        items = actions("javascript", r"tabs[0]; tabs['0']; tabs[i]; tabs['\x30']; tabs[9007199254740993];")
        keys = [access(a.value, "javascript")[1] for a in items]
        self.assertEqual(keys, ["0", "0", None, None, None])

    def test_no_identity_or_shape_assumptions(self):
        for lang, src in [
            ("java", "Box a = resize();"),
            ("javascript", "let a = new Box();"),
            ("python", "a = list()"),
            ("go", "a := Panel{}; b := [2]int{1,2}; c := make([]int, 2); d := &a; e := &[]int{}"),
        ]:
            for a in actions(lang, src):
                with self.subTest(lang=lang, src=src):
                    self.assertFalse(fresh(a.value, lang))
                    self.assertIsNone(members(a.value, lang))
        for lang, src in [
            ("java", "Box panel = new Box(tab); int[][] grid = new int[2][3];"),
            ("javascript", "let a=[tab,,tab], b={...panel}, c={[key]: tab}, d={x: tab, x: other};"),
            ("javascript", "let a = {__proto__: panel}, b=[...tabs];"),
            ("python", "a = [*tabs]; b = {**panels}; c = {width: tab}; d = {f'{tab}': tab}"),
            ("go", "a := map[int]int{key: tab}; b := []int{2: tab}; c := &Panel{tab}"),
        ]:
            for a in actions(lang, src):
                with self.subTest(lang=lang, src=src):
                    self.assertTrue(fresh(a.value, lang))
                    self.assertIsNone(members(a.value, lang))

    def test_unknown_writes_and_invalidations(self):
        for lang, src in [
            ("java", "a = b = panel; paint(width++); tabs[i++] = panel;"),
            ("javascript", "let {width} = panel; draw(a = panel); delete panel.width; a = b = panel;"),
            ("python", "a = b = panel; a, b = tabs; a = b,; draw((a := panel)); del panel.width"),
            ("go", "a, b := left, right; a, b = b, a; var c, d int"),
        ]:
            for item in instructions(lang, src):
                with self.subTest(lang=lang, item=item):
                    self.assertEqual(statement(item, lang), (Action("unknown"),))
        for lang, src in [
            ("java", "int width; width += 1; width++; return;"),
            ("javascript", "let width; width += 1; ++width; return;"),
            ("go", "var width int; width += 1; width++; return"),
        ]:
            declare, add, inc, end = actions(lang, src)
            self.assertEqual([a.kind for a in (declare, add, inc, end)], ["bind", "invalidate", "invalidate", "return"])
            self.assertIsNone(declare.value)
            self.assertTrue(add.compound and inc.compound)
            self.assertEqual(add.value.text, b"1")
            self.assertIsNone(inc.value)
            self.assertIsNone(end.value)

    def test_unwrap_and_limits(self):
        assign, = instructions("python", "panel = (((tab)))")
        self.assertEqual(unwrap(assign.named_child(0).child_by_field_name("right")).text, b"tab")
        many, = actions("python", "tabs = [" + "tab," * 65 + "]")
        self.assertIsNone(members(many.value, "python"))
        huge, = actions("python", "tabs = [" + "tab," * 1200 + "]")
        self.assertEqual(huge.kind, "unknown")

    def test_wrappers_preserve_object_identity(self):
        for lang, source in [
            ("typescript", "let a = <Panel>tab; let b = tab satisfies Panel; let c = (/* ui */ tab)!;"),
            ("java", "Panel a = (Panel) tab; Panel b = ((/* ui */ tab));"),
        ]:
            with self.subTest(lang=lang):
                for item in actions(lang, source):
                    self.assertEqual(item.value.text, b"tab")
        const, = actions("typescript", "const tabs = [tab] as const;")
        self.assertEqual(members(const.value, "typescript")[0][1].text, b"tab")
        pair, = actions("python", "pair = (tab,)")
        self.assertEqual(pair.value.type, "tuple")

    def test_branch_conditions_and_grouped_go_declarations(self):
        branch, = instructions("java", "if (panel.ready) paint(panel);")
        read, = statement(branch.child_by_field_name("condition"), "java")
        self.assertEqual((read.kind, access(read.value, "java")[1]), ("expr", "ready"))
        left, right, blank = actions("go", "var (left = []int{}; right = left;); _ = right")
        self.assertEqual((left.target.text, right.value.text), (b"left", b"left"))
        self.assertEqual((blank.kind, blank.value.text), ("expr", b"right"))
        empty, with_call = actions("java", "Box[] a = new Box[n]; Box[] b = new Box[panel.size()];")
        self.assertEqual(members(empty.value, "java"), ())
        self.assertIsNone(members(with_call.value, "java"))

    def test_compound_rhs_calls_and_no_ops(self):
        for lang in ("java", "javascript", "python", "go"):
            with self.subTest(lang=lang):
                update, = actions(lang, "panel.width += measure(tab);")
                self.assertEqual((update.kind, update.compound, update.value.text),
                                 ("store", True, b"measure(tab)"))
        inc, = actions("javascript", "panel.width++;")
        self.assertEqual((inc.kind, inc.compound, inc.value), ("store", True, None))
        self.assertEqual(actions("python", "pass"), [])
        self.assertEqual(actions("javascript", ";;"), [])

    def test_go_nested_explicit_addresses(self):
        outer, = actions("go", "panel := &Panel{Size: &Size{Width: 8}}")
        inner = dict(members(outer.value, "go"))["Size"]
        self.assertTrue(fresh(inner, "go"))
        self.assertEqual(dict(members(inner, "go"))["Width"].text, b"8")
