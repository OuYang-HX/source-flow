"""First direct reads of writes in source-only UI layout functions."""
import json
import unittest
from unittest.mock import patch

from jstring import Inspector
from jstring.read_obligations import describe
from tests.test_ir import unit


def selected(u, marker="pad=1"):
    start = u.node.start_byte + u.node.text.index(marker.encode())
    name = u.node.named_descendant_for_byte_range(start, start + 3)
    return describe(u, name)


def layout(body):
    return unit("javascript", "function layout(wide){let pad=1;" + body + "}")


class ReadObligationTests(unittest.TestCase):
    def test_reference_paths_have_hand_checked_terminals_and_cycles(self):
        from evaluation.quality.read_paths import fixture

        # Keep the full Cartesian product in the opt-in evaluation command.
        self.assertEqual(fixture(3, 4, 3)[1], "must")    # Both arms read before the loop.
        self.assertEqual(fixture(6, 0, 0)[1], "may")     # A loop can avoid the tail read.
        self.assertEqual(fixture(1, 2, 0)[1], "never")   # Overwrite or return first.
        self.assertEqual(fixture(0, 0, 3)[1], "never")   # Only an infinite path.

    def test_ordered_declarators_and_first_use_ids_across_grammars(self):
        for lang, src in [
            ("java", "class View {int size(){int pad=1, row=pad;return pad+row;}}"),
            ("javascript", "function size(){let pad=1,row=pad;return pad+row;}"),
            ("typescript", "function size(){let pad=1,row=pad;return pad+row;}"),
            ("tsx", "function size(){let pad=1,row=pad;return pad+row;}"),
            ("arkts", "function size(){let pad=1,row=pad;return pad+row;}"),
            ("python", "def size():\n    pad=1\n    row=pad\n    return pad+row"),
            ("go", "package ui\nfunc size() int {pad:=1; row:=pad; return pad+row}"),
            ("c", "int size(){int pad=1,row=pad;return pad+row;}"),
            ("cpp", "int size(){int pad=1,row=pad;return pad+row;}"),
            ("rust", "fn size()->i32{let pad=1;let row=pad;pad+row}"),
        ]:
            with self.subTest(lang=lang):
                u = unit(lang, src)
                report = selected(u, "pad")
                self.assertEqual(report["status"], "must", report)
                row, = report["definitions"]
                only, = row["firstUses"]
                self.assertEqual(row["stops"], [])
                self.assertIn(row["id"], u.reaching.uses[only]["definitions"])
                self.assertEqual(u.reaching.use_nodes[only].start_byte, src.index("pad", src.index("pad") + 3))
                self.assertEqual(len(u.reaching.defs[row["id"]]["uses"]), 2)

    def test_all_first_reads_vs_mixed_and_no_read_paths(self):
        for body, status, count, stops in [
            ("if(wide) return pad; return pad+2;", "must", 2, set()),
            ("if(wide) {let row=2;} else {let row=4;} return pad;", "must", 1, set()),
            ("if(wide) return pad; return 0;", "may", 1, {"exit"}),
            ("if(wide) pad=2; return pad;", "may", 1, {"overwrite"}),
            ("if(wide) pad=2; else return 0; return pad;", "never", 0, {"exit", "overwrite"}),
            ("return 0; return pad;", "never", 0, {"exit"}),
            ("pad=2; paint(pad);", "never", 0, {"overwrite"}),
            ("let row=pad; paint(row);", "must", 1, set()),
        ]:
            with self.subTest(body=body):
                report = selected(layout(body))
                self.assertTrue(report["complete"], report)
                row, = report["definitions"]
                self.assertEqual(report["status"], status)
                self.assertEqual(len(row["firstUses"]), count)
                self.assertEqual({s["kind"] for s in row["stops"]}, stops)

    def test_cycles_include_infinite_paths_and_reenter_the_whole_block(self):
        for body, status, stops in [
            ("while(wide){} return pad;", "may", {"cycle"}),
            ("for(;;){} return pad;", "never", {"cycle"}),
            ("while(wide){if(wide) continue; return pad;} return pad;", "may", {"cycle"}),
            ("while(wide){let row=pad; break;} return pad;", "must", set()),
            ("do {let row=pad;} while(wide); return 0;", "must", set()),
        ]:
            with self.subTest(body=body):
                report = selected(layout(body))
                self.assertEqual(report["status"], status, report)
                self.assertEqual({s["kind"] for s in report["definitions"][0]["stops"]}, stops)
        u = unit("javascript", "function layout(wide){let pad; do {pad=1;} while(wide);return pad;}")
        report = selected(u)
        self.assertEqual(report["status"], "may", report)
        self.assertEqual(report["definitions"][0]["stops"][0]["kind"], "overwrite")

    def test_update_reads_previous_definition_not_its_own_write(self):
        for update in ("pad++", "pad+=1", "pad=pad+1"):
            with self.subTest(update=update):
                u = layout(update + "; return 0;")
                self.assertEqual(selected(u)["status"], "must")
                self.assertEqual(selected(u, update)["status"], "never")
        u = layout("while(wide){pad++;} return pad;")
        self.assertEqual(selected(u)["status"], "must")
        self.assertEqual(selected(u, "pad++")["status"], "must")

    def test_whole_unit_parameter_shadowing_and_filtered_selection(self):
        u = layout("{let pad=2; let row=pad;} return wide;")
        result = describe(u, u.node)
        self.assertTrue(result["complete"], result)
        self.assertEqual(result["selectedDefinitions"], list(range(4)))
        self.assertEqual(result["definitions"][0]["kind"], "parameter")
        self.assertEqual(result["definitions"][0]["status"], "must")
        outer, = selected(u)["definitions"]
        inner, = selected(u, "pad=2")["definitions"]
        self.assertNotEqual(outer["slot"], inner["slot"])
        self.assertEqual((outer["status"], inner["status"]), ("never", "must"))
        self.assertEqual(selected(u, "pad;}")["status"], "unknown")  # A use, not a write.
        v = unit("javascript", "function layout(){let pad; pad=1; return pad;}")
        self.assertEqual(selected(v, "pad;")["selectedDefinitions"], [])
        self.assertEqual(len(describe(v, v.node)["definitions"]), 1)

    def test_switch_and_simple_guard_transfers(self):
        u = unit("java", """class View {int size(int columns) {
            int pad=1;
            switch(columns) {case 0: return pad; case 1: break; default: return pad+1;}
            return pad;
        }}""")
        result = selected(u)
        self.assertEqual(result["status"], "must", result)
        self.assertEqual(len(result["definitions"][0]["firstUses"]), 3)
        u = unit("python", "def size(view):\n    pad=1\n    if view is not None: return pad\n    return 0")
        self.assertEqual(selected(u)["status"], "may")
        self.assertEqual(selected(layout("if(pad) return 1; return 0;"))["status"], "must")

    def test_possible_reads_and_opaque_effects_cannot_prove_either_outcome(self):
        for body in [
            "return wide && pad;", "return wide ? pad : 0;", "wide ||= pad;", "pad ??= 2;",
            "measure(); return pad;", "return measure(pad);", "view.row=pad;", "let row=view.width;",
            "if(wide) return pad; else paint();", "if(wide) throw 0; return pad;",
            "try {return pad;} finally {paint();}", "let paint=()=>pad; return 0;",
            "let row; if(wide) row=2; if(row) return pad; return pad;",
            "let row=1/pad; return pad;", "let row=2; row++; return pad;",
            "let row=1n+2; return pad;", "const row=1; row=2; return pad;",
        ]:
            with self.subTest(body=body):
                report = selected(layout(body))
                self.assertEqual(report["status"], "unknown", report)
                self.assertFalse(report["complete"])
                self.assertTrue(report["reasons"])
                for row in report["definitions"]:
                    self.assertEqual((row["firstUses"], row["stops"]), ([], []))

    def test_implicit_and_potentially_unevaluated_accesses_fail_closed(self):
        for lang, src in [
            ("cpp", "int size(int& row){int pad=1;row=2;return pad;}"),
            ("c", "int size(){int pad=1;int *row=&pad;return pad;}"),
            ("c", "int size(){int pad=1;return sizeof(pad);}"),
            ("go", "package ui\nfunc size() (pad int) {pad=1; return}"),
            ("java", "class View {int size(Boolean wide){int pad=1; if(wide)return pad;return pad;}}"),
            ("java", "class View {int size(Object box){int pad=1; View row=(View)(box);return pad;}}"),
            ("java", "class View {int size(){int pad=1; pad/=0;return pad;}}"),
            ("python", "def size(view):\n    pad=1\n    if view: return pad\n    return pad"),
            ("javascript", "function layout(){return 0; let pad=1; return pad;}"),
            ("javascript", "function layout(pad=1,row=pad){return row;}"),
        ]:
            with self.subTest(lang=lang):
                report = selected(unit(lang, src))
                self.assertEqual(report["status"], "unknown", report)

    def test_budget_failures_keep_no_partial_evidence(self):
        for limit in ("_MAX_WORK", "_MAX_EVIDENCE", "_MAX_EXPRESSION"):
            with self.subTest(limit=limit), patch("jstring.read_obligations." + limit, 1):
                report = selected(layout("if(wide) return pad; return pad+2;"))
                self.assertEqual(report["status"], "unknown", report)
                self.assertIn("limit exceeded", str(report["reasons"]))
                self.assertEqual(report["definitions"][0]["firstUses"], [])
        u = layout("let " + ",".join(f"cell{i}=2" for i in range(129)) + ";return pad;")
        self.assertFalse(selected(u)["complete"])
        self.assertEqual(selected(u)["definitions"], [])

    def test_lazy_index_and_public_result_isolation(self):
        u = layout("let label='PrivateHeading'; return pad;")
        self.assertNotIn("read_obligations", vars(u))
        result = selected(u)
        self.assertEqual(result["status"], "must")
        with patch.object(u.read_obligations, "_search", side_effect=AssertionError):
            self.assertEqual(selected(u), result)
        src = u.node.text.decode()
        i = src.index("pad")
        inspector = Inspector({"view.js": src})
        a, b = inspector.at_many("view.js", [(i, i + 3)] * 2, facts="obligations")
        row = a["facts"]["obligations"]
        self.assertEqual(row, result)
        for token in ("PrivateHeading", "pad", "layout", "wide"):
            self.assertNotIn(token, json.dumps(row))
        row["definitions"][0]["firstUses"].clear()
        self.assertNotEqual(a, b)
        self.assertEqual(b, inspector.at("view.js", i, i + 3, facts="obligations"))
