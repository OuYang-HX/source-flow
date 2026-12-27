import unittest

from jstring import Evaluator


def selected(body, signature="void draw(boolean compact)"):
    """The guillemets delimit the exact selected expression, even after UTF-8 text."""
    source = (
        'class App { static final String title = "Home"; String caption; '
        + signature + " { " + body + " } }"
    )
    before, rest = source.split("«")
    target, after = rest.split("»")
    evaluator = Evaluator({"App.java": before + target + after})
    start = len(before.encode())
    return evaluator.at("App.java", start, start + len(target.encode()))


class LocalFlowTests(unittest.TestCase):
    def test_copy_and_overwrite(self):
        value = selected('''
            final String first = "书签", copy = first;
            var name = copy;
            String title = "Old";
            title = "New";
            repaint();
            show(«name + ": " + title»);
        ''')
        self.assertEqual(value.values, ("书签: New",))

    def test_assignment_uses_previous_value(self):
        value = selected('String title = "Open"; title = «title + "…"»; title = "Close";')
        self.assertEqual(value.values, ("Open…",))
        value = selected('String title = "Open"; this.caption = «title»;', "App()")
        self.assertEqual(value.values, ("Open",))

    def test_block_locals_expire_and_outer_writes_survive(self):
        value = selected('''
            java.lang.String saved;
            { String title = "Files"; saved = title; }
            show(«title + "/" + saved»);
        ''')
        self.assertEqual(value.values, ("Home/Files",))

    def test_parameter_shadows_field(self):
        for signature in ("App(String title)", "void draw(String... title)", "void draw(Object title)"):
            with self.subTest(signature=signature):
                self.assertEqual(selected("show(«title»);", signature).reason, "parameter: title")
        value = selected('title = "Files"; show(«title»);', "App(String title)")
        self.assertEqual(value.values, ("Files",))

    def test_unsupported_or_unknown_local_shadows_field(self):
        for decl in ('Object title = "Files";', 'var title = chooseTitle();', 'String[] title = {};'):
            with self.subTest(decl=decl):
                self.assertEqual(selected(decl + ' show(«title»);').kind, "unknown")

    def test_if_else_and_optional_else(self):
        value = selected('''
            String title;
            if (compact) title = "New";
            else { title = "New file"; }
            show(«title»);
        ''')
        self.assertEqual(value.kind, "finite")
        self.assertCountEqual(value.values, ("New", "New file"))
        value = selected('String title="Full"; if (compact) title="Short"; show(«title»);')
        self.assertCountEqual(value.values, ("Short", "Full"))

    def test_only_reachable_branches_contribute(self):
        for exit_stmt in ("return;", "throw new IllegalStateException();"):
            with self.subTest(exit_stmt=exit_stmt):
                value = selected(
                    'String title; if (compact) { ' + exit_stmt +
                    ' } else title = "Tools"; show(«title»);'
                )
                self.assertEqual(value.values, ("Tools",))
        value = selected('String title="Full"; if (false) title="Short"; show(«title»);')
        self.assertEqual(value.values, ("Full",))

    def test_target_inside_branch(self):
        value = selected('''
            String title = "Files";
            if (compact) { title = "New"; }
            else { title = title + " menu"; show(«title»); }
        ''')
        self.assertEqual(value.values, ("Files menu",))

    def test_unknown_branch_loses_previous_value(self):
        value = selected('String title="Full"; if (compact) title=chooseTitle(); show(«title»);')
        self.assertEqual(value.kind, "unknown")

    def test_append_preserves_candidates_and_unknowns(self):
        value = selected('String title="New"; title += compact ? " tab" : " file"; show(«title»);')
        self.assertCountEqual(value.values, ("New tab", "New file"))
        self.assertEqual(selected('String title="a"; title+=title; show(«title»);').values, ("aa",))
        self.assertEqual(selected('String title=read(); title+="!"; show(«title»);').kind, "unknown")

    def test_unsupported_write_invalidates_previous_value(self):
        for stmt in (
            'title += read();',
            'title += 1;',
            'while (compact) { title = "Short"; }',
            'for (String item : items) title = item;',
            'try { title = "Short"; } finally { refresh(); }',
            'show(title = "Short");',
            'if ((title = "Short") != null) refresh();',
            'String copy = (title = "Short");',
        ):
            with self.subTest(stmt=stmt):
                value = selected('String title="Full"; ' + stmt + ' show(«title»);')
                self.assertEqual(value.kind, "unknown")
                self.assertNotEqual(value.reason, "Java parse error")

    def test_unaffected_local_and_later_overwrite(self):
        value = selected('''
            String title="Old", prefix="File";
            while (compact) title="Short";
            title="New";
            show(«prefix + title»);
        ''')
        self.assertEqual(value.values, ("FileNew",))

    def test_no_stale_read_within_call_or_unsupported_scope(self):
        for body in (
            'String title = "Full"; show(title = "Short", «title»);',
            'for (String title : items) show(«title»);',
            'onClick(title -> show(«title»));',
            'if (!(item instanceof String title)) return; show(«title»);',
            'if (item instanceof Pair(String title, String other)) show(«title»);',
        ):
            with self.subTest(body=body):
                value = selected(body)
                self.assertEqual(value.kind, "unknown")
                self.assertNotEqual(value.reason, "Java parse error")

    def test_batch_keeps_distinct_use_points_and_input_order(self):
        source = (
            'class App { void draw(boolean compact) { String title="Before"; show(title); '
            'if (compact) { title = "Short"; show(title); } show(title); } }'
        )
        points = [i + 5 for i in range(len(source)) if source.startswith("show(", i)]
        queries = [(points[i], points[i] + 5, "title") for i in [2, 0, 1, 2]]
        values = Evaluator({"App.java": source}).at_many("App.java", queries)
        self.assertCountEqual(values[0].values, ("Before", "Short"))
        self.assertEqual(values[1].values, ("Before",))
        self.assertEqual(values[2].values, ("Short",))
        self.assertEqual(values[3], values[0])
