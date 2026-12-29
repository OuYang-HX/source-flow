"""Classroom examples for read-time local initialization, never executed."""
import json
import unittest
from unittest.mock import patch

from jstring import Inspector
from tests.test_ir import unit


def read(ext, marked):
    source = marked.replace("@", "")
    name = marked.split("@")[1][:3]
    start = len(marked.split("@")[0].encode())
    view = Inspector({"view." + ext: source})
    return view.at("view." + ext, start, start + len(name), facts="initialization")["facts"]["initialization"]


class InitializationTests(unittest.TestCase):
    def check(self, ext, source, status, states, initialized):
        result = read(ext, source)
        self.assertEqual(result["status"], status, result)
        self.assertEqual(set(result["states"]), set(states))
        self.assertIs(result["definitelyInitialized"], initialized)
        if status == "unknown":
            self.assertIsNone(result["definitelyAssigned"])
            self.assertFalse(result["complete"])
            self.assertTrue(result["reasons"])
        else:
            self.assertTrue(result["complete"], result)
            self.assertIs(result["definitelyAssigned"], status == "assigned")
            row, = result["uses"]
            self.assertEqual(result["selectedUses"], [row["id"]])
            self.assertEqual(row["states"], result["states"])

    def test_language_initialization_and_static_assignment_are_separate(self):
        for ext, src, state, initialized in [
            ("js", "function size(){let pad;return @pad;}", "js-undefined", True),
            ("go", "package ui\nfunc size() int {var pad int;return @pad}", "go-zero", True),
            ("go", "package ui\nfunc size() (pad int) {return @pad}", "go-zero", True),
            ("c", "int size(){int pad;return @pad;}", "c-indeterminate", False),
            ("cpp", "int size(){int pad;return @pad;}", "cpp-uninitialized", False),
            ("java", "class V {int size(){int pad;return @pad;}}", "java-unassigned", False),
            ("rs", "fn size()->i32{let pad:i32;@pad}", "rust-unassigned", False),
            ("py", "def size():\n    pad=@pad+2\n    return pad", "python-unbound", False),
        ]:
            with self.subTest(ext=ext, src=src):
                self.check(ext, src, "implicit" if initialized else "unassigned", [state], initialized)

    def test_python_implicit_local_branch_iteration_and_overwrite(self):
        for body, status in [
            ("if wide: pad=1", "mixed"),
            ("if wide: pad=1\n    else: pad=2", "assigned"),
            ("if wide: pad=1\n    pad=3", "assigned"),
            ("if wide: return 0\n    pad=3", "assigned"),
            ("for pad in widths: pass", "mixed"),
        ]:
            with self.subTest(body=body):
                states = ["assigned", "python-unbound"] if status == "mixed" else ["assigned"]
                self.check("py", f"def size(wide,widths):\n    {body}\n    return @pad", status, states, status == "assigned")

    def test_lexical_hiding_and_var_hoisting(self):
        self.check("js", "function size(){return @pad;var pad=2;}", "implicit", ["js-undefined"], True)
        self.check("js", "function size(){pad=3;var pad;return @pad;}", "assigned", ["assigned"], True)
        self.check("js", "function size(){let pad=3;{return @pad;let pad=2;}}", "unassigned", ["js-tdz"], False)
        self.check("js", "function size(){let pad=3;{let pad;}return @pad;}", "assigned", ["assigned"], True)
        self.check("go", "package ui\nfunc size(wide bool) int {var pad int; if wide {pad:=2;return pad};return @pad}",
                   "implicit", ["go-zero"], True)

    def test_logical_write_reads_old_binding_and_can_skip_assignment(self):
        for ext in ("js", "ts", "tsx", "ets"):
            for op in ("&&=", "||=", "??="):
                with self.subTest(ext=ext, op=op):
                    head = "function size(wide){let pad;if(wide)pad=2;"
                    self.check(ext, head + "@pad" + op + "3;return pad;}", "mixed", ["assigned", "js-undefined"], True)
                    after = head + "pad" + op + "3;return @pad;}"
                    if op == "&&=":
                        self.check(ext, after, "mixed", ["assigned", "js-undefined"], True)
                    else:
                        self.check(ext, after, "assigned", ["assigned"], True)
        self.check("js", "function size(){let pad;(pad)??=2;return @pad;}", "assigned", ["assigned"], True)
        self.check("js", "function size(){let pad;pad&&=2;return @pad;}", "implicit", ["js-undefined"], True)
        self.check("js", "function size(row){let pad;pad&&=@row;return pad;}", "unknown", [], None)

    def test_backedges_and_declaration_order(self):
        for body, status in [
            ("do{pad=3;}while(wide);", "assigned"),
            ("while(wide){pad=3;break;}", "mixed"),
            ("do{if(wide)continue;pad=3;}while(wide);", "mixed"),
            ("while(wide){pad=2;}pad=3;", "assigned"),
        ]:
            with self.subTest(body=body):
                states = ["assigned", "java-unassigned"] if status == "mixed" else ["assigned"]
                self.check("java", "class V{int size(boolean wide){int pad;" + body + "return @pad;}}",
                           status, states, status == "assigned")
        self.check("js", "function size(wide){let pad;while(wide){let row=@pad;pad=2;}return 0;}",
                   "mixed", ["assigned", "js-undefined"], True)
        self.check("c", "int size(){int pad=2,row=@pad;return row;}", "assigned", ["assigned"], True)
        self.check("java", "class V{int size(){int pad,row=@pad;return row;}}",
                   "unassigned", ["java-unassigned"], False)

    def test_unproven_uses_and_exception_paths_do_not_establish_later_writes(self):
        for ext, src in [
            ("js", "function size(){let row=pad;let pad=3;return @row;}"),
            ("js", "function size(wide){let pad;if(wide && (pad=2))return pad;return @pad;}"),
            ("js", "function size(wide){let pad;return wide ? @pad : 2;}"),
            ("js", "function size(){let pad=2;return 0;return @pad;}"),
            ("js", "function size(){let pad=2;let label=()=>pad;return @pad;}"),
            ("js", "function size(){let pad=2;try{pad=3;}catch(e){}return @pad;}"),
            ("py", "def size():\n    pad=pad+2\n    return @pad"),
            ("c", "int size(){static int pad;return @pad;}"),
            ("c", "int size(){int pad;int *row=&pad;return @pad;}"),
            ("cpp", "int size(){int pad;resize(pad);return @pad;}"),
            ("cpp", "int size(){int pad;return sizeof(@pad);}"),
            ("rs", "fn size(pad:Cell)->Cell{let row=pad;@pad}"),
        ]:
            with self.subTest(ext=ext, src=src):
                self.check(ext, src, "unknown", [], None)
        self.check("js", "function size(){let pad;let row=pad;return @row;}", "assigned", ["assigned"], True)

    def test_lazy_per_slot_queries_and_reaching_evidence(self):
        u = unit("javascript", "function size(wide){let pad;if(wide)pad=2;return pad;}")
        self.assertNotIn("initialization", vars(u))
        target = next(n for n in u.reaching.use_nodes if n.text == b"pad")
        first = u.initialization.describe(target)
        self.assertEqual(len(u.initialization.results), 1)
        with patch.object(u.initialization, "_solve", side_effect=AssertionError):
            self.assertEqual(first, u.initialization.describe(target))
        all_reads = u.initialization.describe(u.node)
        self.assertTrue(all_reads["complete"], all_reads)
        self.assertEqual(len(all_reads["uses"]), 2)
        for row in all_reads["uses"]:
            current = u.reaching.uses[row["id"]]
            for key in ("slot", "definitions", "byteOffset", "block"):
                self.assertEqual(row[key], current[key])

    def test_budget_output_redaction_and_detachment(self):
        with patch("jstring.initialization._MAX_WORK", 1):
            report = read("js", "function size(){let pad=3;return @pad;}")
            self.assertEqual(report["status"], "unknown")
            self.assertIn("limit exceeded", str(report["reasons"]))
            self.assertEqual(report["states"], [])
        source = "function size(){let pad='PrivateTitle';return pad;}"
        view = Inspector({"view.js": source})
        i = source.rindex("pad")
        a, b = view.at_many("view.js", [(i, i+3)] * 2, facts="initialization")
        detail = a["facts"]["initialization"]
        for token in ("pad", "size", "PrivateTitle"):
            self.assertNotIn(token, json.dumps(detail))
        detail["uses"][0]["states"].clear()
        self.assertNotEqual(a, b)
        self.assertEqual(b, view.at("view.js", i, i+3, facts="initialization"))
