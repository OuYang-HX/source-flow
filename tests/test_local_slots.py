"""Only ordinary hand-written school layout text is parsed in these tests."""
import json
import unittest

from evaluation.quality import local_slots as panel
from jstring import Inspector
from jstring.local_slots import describe
from jstring.local_uses import describe as prior
from jstring.structure import enclosing


def _args(view, file, start):
    node = view.evaluator.exact_node(file, start, start + 1)
    unit = view._unit(enclosing(node), view.evaluator.language_of(file))
    return view._ensure_flow(), file, node, unit


def _select(file, marked):
    start = marked.encode().index(b"@")
    view = Inspector({file: marked.replace("@", "")})
    return describe(*_args(view, file, start))


def _starts(rows):
    return [x["byteOffset"]["start"] for x in rows]


class LocalSlots(unittest.TestCase):
    def assertRejected(self, row):
        self.assertEqual(row["status"], "unknown")
        self.assertFalse(row["complete"])
        self.assertTrue(row["reasons"])
        self.assertEqual(row["assumptions"], [])
        self.assertEqual(row["firstUses"], [])
        self.assertEqual(row["stops"], [])
        for name in ("declaration", "definition", "bindingKind"):
            self.assertIsNone(row[name])

    def test_conditional_parameter_write_has_a_mandatory_reader_and_two_origins(self):
        src = "// 图层\nclass A {int draw(boolean g,int x){ if(g){@x=3;}return x;}}"
        row = _select("A.java", src)
        self.assertEqual((row["bindingKind"], row["status"]), ("parameter", "must"))
        self.assertFalse(row["declaration"]["withoutInitializer"])
        use, = row["firstUses"]
        incoming = use["reachingDefinitions"]
        self.assertEqual([d["kind"] for d in incoming], ["parameter", "assignment"])
        self.assertEqual(_starts(incoming), [src.encode().index(b"x"), src.encode().index(b"@")])
        self.assertEqual(incoming[1], row["definition"])
        self.assertEqual(incoming[0]["byteOffset"], row["declaration"]["byteOffset"])
        self.assertEqual(use["line"], 2)
        self.assertEqual(row["stops"], [])

    def test_prior_rhs_and_short_circuit(self):
        src = "class A {int draw(int x,boolean g){@x=x;if(g && x>0)return 1;return 0;}}"
        result = _select("A.java", src)
        self.assertEqual(result["status"], "may")
        self.assertEqual([s["kind"] for s in result["stops"]], ["exit"])
        self.assertEqual(_starts(result["firstUses"]), [src.index("x>") - 1])
        old = src.replace("g &&", "false &&")
        self.assertEqual(_select("A.java", old)["status"], "never")

    def test_blank_arms_and_overwrite(self):
        for file, text in (
            ("A.java", "class A{int draw(boolean g){int x; if(g){@x=5;}else{x=7;}return x;}}"),
            ("A.ts", "function draw(g:boolean){let x:number; if(g){@x=5;}else{x=7;}return x;}"),
            ("A.c", "int draw(int g){int x;if(g){@x=5;}else{x=7;}return x;}"),
            ("A.go", "package a\nfunc draw(g bool) int {var x int;if g {@x=5} else {x=7};return x}"),
            ("A.rs", "fn draw(g:bool)->i32{let mut x:i32;if g {@x=5;}else{x=7;}return x;}"),
        ):
            with self.subTest(file=file):
                row = _select(file, text)
                self.assertEqual(row["status"], "must", row)
                self.assertEqual(row["bindingKind"], "local")
                self.assertTrue(row["declaration"]["withoutInitializer"])
                self.assertEqual(_starts(row["firstUses"][0]["reachingDefinitions"]),
                                 [text.index("@"), text.index("x=7") - 1])
        result = _select("A.js", "function draw(x){@x=1;x=3;return x;}")
        self.assertEqual(result["status"], "never")
        self.assertEqual([s["kind"] for s in result["stops"]], ["overwrite"])
        self.assertNotEqual(result["stops"][0]["definition"], result["definition"]["id"])

    def test_scope_representative_is_not_a_runtime_initializer(self):
        text = "def draw(g):\n    if g:\n        x=3\n    else:\n        @x=4\n    return x\n"
        result = _select("a.py", text)
        self.assertEqual(result["status"], "must")
        self.assertEqual(result["declaration"]["line"], 3)
        self.assertEqual(result["definition"]["line"], 5)
        self.assertFalse(result["declaration"]["withoutInitializer"])
        self.assertEqual([d["line"] for d in result["firstUses"][0]["reachingDefinitions"]], [3, 5])

    def test_go_short_declaration_rhs_sees_outer_slot(self):
        src = "package a\nfunc f(x int,g bool) int { @x=1; if g {x:=x;return x};return x}"
        row = _select("a.go", src)
        self.assertEqual(row["status"], "must")
        self.assertEqual(_starts(row["firstUses"]), [src.index(":=x") + 1, src.rindex("x") - 1])
        self.assertEqual({u["slot"] for u in row["firstUses"]}, {row["declaration"]["slot"]})

    def test_lexical_ambiguities_and_implicit_reads_rejected(self):
        for file, text in (
            ("A.java", "class A {int draw(int x){@x=4;{int x=2;return x;}}}"),
            ("A.java", "class A {int draw(boolean b){int x; if(b){@x=2;}return x;}}"),
            ("A.java", "class A {int draw(boolean b){while(b){int x; @x=2;} return 4;}}"),
            ("A.java", "class A {int draw(final int x){@x=4;return x;}}"),
            ("A.js", "function f(x){@x=4;return arguments[0];}"),
            ("A.ts", "function f(x:number){if(x){@x=1;let x:number;}return x;}"),
            ("A.js", "function f(x){let y;@x=y;return x;}"),
            ("A.js", "function f(x){@x=1;return (y)=>x;}"),
            ("A.py", "def f(x):\n    @x=1\n    return outside\n"),
            ("A.go", "package a\nfunc f(x int) (n int) { @x=1; return }"),
            ("A.cpp", "int f(int &x){@x=4;return x;}"),
            ("A.c", "int f(int x){@x=4;return x/x;}"),
            ("A.rs", "fn f(x:i32)->i32 { @x=1; x }"),
        ):
            with self.subTest(file=file, code=text):
                self.assertRejected(_select(file, text))

    def test_conservative_reaching_superset_and_guarded_condition(self):
        row = _select("a.js", "function f(x){@x=1;if(false){x=2;}return x;}")
        self.assertEqual(row["status"], "must")
        self.assertEqual(len(row["firstUses"][0]["reachingDefinitions"]), 2)
        self.assertTrue(any("unrefined" in s for s in row["assumptions"]))
        self.assertRejected(_select("a.js", "function f(x){if(false){@x=2;}return x;}"))

    def test_cache_does_not_broaden_another_fact_or_leak_evidence(self):
        file = "A.java"
        source = "class Palette{int align(int x){x=5;return x;}}"
        pos = source.index("x=5")
        for order in (False, True):
            view = Inspector({file: source})
            args = _args(view, file, pos)
            if order:
                self.assertRejected(prior(*args) | {"bindingKind": None})
            result = describe(*args)
            self.assertEqual(result["status"], "must")
            self.assertNotIn("Palette", json.dumps(result))
            self.assertNotIn("align", json.dumps(result))
            result["firstUses"][0]["reachingDefinitions"][0]["byteOffset"].clear()
            self.assertTrue(describe(*args)["firstUses"][0]["reachingDefinitions"][0]["byteOffset"])
            self.assertRejected(prior(*args) | {"bindingKind": None})
            self.assertRejected(describe(None, *args[1:]))
            self.assertRejected(describe(*args[:3], None))
            self.assertRejected(describe(args[0], "other.java", *args[2:]))
            updated = view.updated({file: source.replace("return x", "return 7")})
            self.assertRejected(describe(updated._ensure_flow(), *args[1:]))
            self.assertEqual(describe(*_args(updated, file, pos))["status"], "never")

    def test_aggregate_budget_and_isolation_on_hit(self):
        file = "A.java"
        # Two readers with 33 incoming writes each exceed the combined budget.
        # A separate write in the same method still has one exact reader.
        for n in (30, 31):
            src = ("class A {int f(int x,boolean b){int y=1;int z=y;"
                   + ("if(b){x=4;}" * n) + "if(b){x=8;}if(b){return x;}return x;}}")
            view = Inspector({file: src})
            args = _args(view, file, src.index("x=8"))
            first = describe(*args)
            if n == 30:
                self.assertEqual(first["status"], "must")
                self.assertEqual(sum(len(u["reachingDefinitions"]) for u in first["firstUses"]), 64)
            else:
                self.assertRejected(first)
            self.assertEqual(describe(*_args(view, file, src.index("y=1")))["status"], "must")
            self.assertEqual(describe(*args), first)

    def test_frozen_independent_ledger(self):
        data = panel.register()
        self.assertEqual(panel.digest(data), "23762fb58140ada1fbce3ee08d9f5d0a12b14ceb98cccbf8f8a97631a7066e2f")
        self.assertEqual(data["inventory"]["joins"], 73)
        self.assertEqual(data["inventory"]["cases"], 316)
