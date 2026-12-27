"""Backward live-local sets on real, in-memory UI function graphs."""
import unittest

from jstring.bindings import Bindings
from jstring.liveness import liveness
if __package__:
    from .test_control import at, graph
else:
    from test_control import at, graph


def analyze(lang, source, **options):
    cfg = graph(lang, source)
    symbols = Bindings(cfg.unit, lang, **options).describe(cfg.unit)
    return cfg, liveness(symbols, cfg.describe(cfg.unit))


class LivenessTests(unittest.TestCase):
    def check(self, lang, source):
        cfg, report = analyze(lang, source)
        self.assertTrue(report["complete"], report["reasons"])
        blocks = {b["id"]: b for b in report["blocks"]}
        self.assertEqual(blocks[1]["liveOut"], [])
        self.assertEqual(blocks[1]["liveIn"], [])

        def block(marker):
            return blocks[at(cfg, marker)["selectedBlock"]]

        return report["variables"], blocks[0], block

    def test_conditional_overwrite_keeps_original_value_on_other_path(self):
        variables, entry, block = self.check("python", '''def render(compact, base):
    title = base
    if compact:
        title = "Small"
    caption(title)
''')
        ids = {v["name"]: v["id"] for v in variables}
        self.assertCountEqual(entry["liveIn"], [ids["base"], ids["compact"]])
        self.assertEqual(block("if compact")["liveOut"], [ids["title"]])
        self.assertEqual(block("Small")["liveIn"], [])
        self.assertEqual(block("Small")["writes"], [ids["title"]])
        self.assertEqual(block("caption")["liveIn"], [ids["title"]])
        self.assertEqual(block("caption")["liveOut"], [])

    def test_counted_loop_reaches_fixed_point_through_update(self):
        variables, entry, block = self.check("java", """class View { void render(int limit) {
            for (int i=0; i<limit; i++) { caption(i); }
            footer();
        } }""")
        ids = {v["name"]: v["id"] for v in variables}
        self.assertEqual(entry["liveIn"], [ids["limit"]])
        self.assertEqual(block("int i")["writes"], [ids["i"]])
        self.assertEqual(block("i++")["reads"], [ids["i"]])
        self.assertEqual(block("i++")["writes"], [ids["i"]])
        self.assertCountEqual(block("i++")["liveOut"], ids.values())
        self.assertCountEqual(block("caption")["liveIn"], ids.values())
        self.assertEqual(block("footer")["liveIn"], [])

    def test_unreachable_read_does_not_propagate_through_return_or_raise(self):
        variables, entry, block = self.check("python", """def render(active, title):
    if active:
        return
    else:
        raise ValueError()
    caption(title)
""")
        active = next(v["id"] for v in variables if v["name"] == "active")
        self.assertEqual(entry["liveIn"], [active])
        self.assertEqual(block("return")["liveOut"], [])
        self.assertEqual(block("raise")["liveOut"], [])

    def test_shadowed_names_keep_separate_declaration_ids(self):
        variables, entry, block = self.check("javascript", """function render() {
            let width = 8;
            { let width = 4; caption(width); }
            footer(width);
        }""")
        outer, inner = sorted(variables, key=lambda v: v["declaration"]["line"])
        self.assertEqual([outer["name"], inner["name"]], ["width", "width"])
        self.assertNotEqual(outer["id"], inner["id"])
        self.assertEqual(entry["liveIn"], [])
        self.assertEqual(block("caption")["reads"], [inner["id"]])
        self.assertCountEqual(block("caption")["liveIn"], [outer["id"], inner["id"]])
        self.assertEqual(block("caption")["liveOut"], [outer["id"]])
        self.assertEqual(block("footer")["reads"], [outer["id"]])

    def test_incomplete_inputs_do_not_look_like_empty_live_sets(self):
        for source, options in [
            ("def render(title):\n    caption(title)", {"max_nodes": 2}),
            ("def render():\n" + "    caption()\n" * 270, {}),
            ("def render():\n    try: caption()\n    finally: footer()", {}),
        ]:
            _, result = analyze("python", source, **options)
            self.assertFalse(result["complete"])
            self.assertTrue(result["reasons"])
            self.assertEqual((result["blocks"], result["variables"]), ([], []))
        variables, entry, block = self.check("python", "def render(): caption('Welcome')")
        self.assertEqual(variables, [])
        self.assertEqual(entry["liveOut"], [])
        self.assertEqual(block("caption")["liveIn"], [])
