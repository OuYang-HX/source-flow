"""Forward definition-use edges over synthetic user-interface code."""
import unittest

from tests.test_ir import public, unit


def lines(report, key="reachingDefinitions"):
    return {report["definitions"][i]["line"] for i in report[key]}


class ReachingTests(unittest.TestCase):
    def test_branch_kills_old_definition_and_reverse_edges_agree(self):
        src = """def render(active):
    pad = 1
    if active:
        pad = 2
    else:
        pad = 3
    return pad
"""
        result = public(src, "pad", "reaching", "py")
        self.assertTrue(result["complete"], result["reasons"])
        self.assertEqual(lines(result), {4, 6})
        selected, = result["selectedUses"]
        self.assertFalse(result["uses"][selected]["mayBeUnassigned"])
        self.assertEqual(result["selectedDefinitions"], [])
        for definition in result["definitions"]:
            for i in definition["uses"]:
                self.assertIn(definition["id"], result["uses"][i]["definitions"])
        for use in result["uses"]:
            for d in use["definitions"]:
                self.assertIn(use["id"], result["definitions"][d]["uses"])
        earlier = public(src, "pad = 2", "reaching", "py")
        self.assertEqual(lines(earlier, "selectedDefinitions"), {4})
        self.assertEqual(earlier["reachedUses"], [selected])

    def test_unassigned_and_self_reference_do_not_see_future_definitions(self):
        for src, ext, expected in [
            ("def f(active):\n    if active: pad=2\n    return pad", "py", {2}),
            ("function f(active){\n let pad;\n if(active) pad=2;\n return pad;}", "js", {2, 3}),
            ("function f(){let pad=1; {let pad=pad;}}", "js", set()),
        ]:
            with self.subTest(src=src):
                result = public(src, "pad", "reaching", ext)
                self.assertTrue(result["complete"], result["reasons"])
                read, = result["selectedUses"]
                self.assertTrue(result["uses"][read]["mayBeUnassigned"])
                self.assertEqual(lines(result), expected)

    def test_declarators_and_lexical_shadowing(self):
        for lang, src in [
            ("javascript", "function f(){let x=1,y=x;{let x=2; paint(x);}return x;}"),
            ("c", "int f(){int x=1,y=x;{int x=2; paint(x);}return x;}"),
            ("cpp", "int f(){int x=1,y=x;{int x=2; paint(x);}return x;}"),
        ]:
            with self.subTest(lang=lang):
                u = unit(lang, src)
                result = u.reaching.describe(u.node)
                self.assertTrue(result["complete"], result["reasons"])
                declarations = {d["slot"]: d for d in result["definitions"]}
                self.assertEqual(len(declarations[0]["uses"]), 2)
                self.assertEqual(len(declarations[2]["uses"]), 1)
                for use in result["uses"]:
                    self.assertEqual(use["definitions"], [declarations[use["slot"]]["id"]])
                    self.assertFalse(use["mayBeUnassigned"])

    def test_loop_backedge_converges_and_update_reads_old_values(self):
        src = """function render(active){
            let pad=0;
            while(active){
                pad++;
            }
            return pad;
        }"""
        result = public(src, "pad", "reaching")
        self.assertTrue(result["complete"])
        self.assertEqual(lines(result), {2, 4})
        update = public(src, "pad++", "reaching")
        self.assertEqual(lines(update), {2, 4})
        self.assertEqual(lines(update, "selectedDefinitions"), {4})
        self.assertEqual(len(update["reachedUses"]), 2)

    def test_logical_assignments_preserve_skipped_definition(self):
        for op in ("&&=", "||=", "??="):
            with self.subTest(op=op):
                src = f"function f(active){{\n let pad=1;\n pad {op} active;\n return pad;}}"
                result = public(src, "pad", "reaching")
                self.assertEqual(lines(result), {2, 3})
                row, = [r for r in public(src, "pad")["instructions"] if r["op"] == "invalidate"]
                self.assertIs(row["conditional"], True)

    def test_no_link_from_dead_code_or_into_dead_read(self):
        result = public("""function f(){
            let pad=3;
            return pad;
            pad=4;
            paint(pad);
        }""", "pad", "reaching")
        self.assertTrue(result["complete"])
        self.assertEqual(result["selectedUses"], [])
        self.assertEqual(len(result["uses"]), 1)
        dead, = [d for d in result["definitions"] if not d["reachable"]]
        self.assertEqual((dead["line"], dead["uses"]), (4, []))

    def test_handler_sees_before_and_partial_completion_of_throwing_statement(self):
        for ext, src in [
            ("py", """def render():
    pad=1
    try: pad=measure()
    except Bad as err: fallback(err, pad)
"""),
            ("java", """class V {void render(){
                int pad=1;
                try {pad=measure();}
                catch(Bad err){fallback(err,pad);}
            }}"""),
            ("js", """function render(){
                let pad=1;
                try {pad=measure();}
                catch(err){fallback(err,pad);}
            }"""),
        ]:
            with self.subTest(ext=ext):
                result = public(src, "pad", "reaching", ext)
                self.assertTrue(result["complete"], result["reasons"])
                self.assertEqual(lines(result), {2, 3})
                error = public(src, "err", "reaching", ext)
                definition, = error["reachingDefinitions"]
                self.assertEqual(error["definitions"][definition]["kind"], "catch")
                self.assertFalse(error["uses"][error["selectedUses"][0]]["mayBeUnassigned"])

    def test_finally_copies_and_early_return_do_not_pollute_join(self):
        src = """function render(done){
            let pad=1;
            try {
                if(done){pad=2;return;}
                pad=3;
            } finally {paint(pad);}
            return pad;
        }"""
        result = public(src, "pad", "reaching")
        self.assertEqual(lines(result), {5})
        cleanup = public(src, "paint(pad)", "reaching")
        self.assertEqual(len(cleanup["selectedBlocks"]), 3)
        self.assertEqual(len(cleanup["selectedUses"]), 3)
        self.assertEqual(lines(cleanup), {2, 4, 5})

    def test_nonfallthrough_switch_cases_and_breaks(self):
        src = """class V {int render(int n){
            int pad=1;
            switch(n){
                case 1: pad=2; break;
                case 2: pad=3;
                default: pad=4;
            }
            return pad;
        }}"""
        result = public(src, "pad", "reaching", "java")
        self.assertTrue(result["complete"], result["reasons"])
        self.assertEqual(lines(result), {4, 6})

    def test_high_fan_in_stops_before_partial_definition_links_escape(self):
        src = "function f(active){let pad=1;" + "if(active)pad=2;" * 70 + "paint(pad);" * 65 + "}"
        result = public(src, "pad", "reaching")
        self.assertFalse(result["complete"])
        self.assertIn("definition link limit", str(result["reasons"]))
        self.assertNotIn("definitions", result)
        self.assertNotIn("uses", result)
