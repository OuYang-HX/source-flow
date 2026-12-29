"""Public, source-only checks of local loop proofs and their rejection paths."""
import json
import unittest

from jstring import Inspector


def _source(body, language):
    if language == "py":
        return "def layout(wide):\n    " + body.replace("\n", "\n    ") + "\n"
    return "class Canvas { void layout(boolean wide) { " + body + " } }"


def _query(body, language="py"):
    marked = _source(body, language)
    file, start = "view." + language, marked.index("@")
    source = marked.replace("@", "")
    point = file, source.count("\n", 0, start) + 1, start - source.rfind("\n", 0, start)
    return Inspector({file: source}), point


def _fact(body, language="py", *, unit=False):
    view, point = _query(body, language)
    return view.at_position(*point, facts="loops", unit=unit)["facts"]["loops"]


class LoopTests(unittest.TestCase):
    def assertProof(self, value, status, proof):
        self.assertTrue(value["complete"], value["reasons"])
        self.assertEqual(value["status"], status)
        self.assertIs(value["bounded"], status == "bounded")
        self.assertEqual(value["proof"], proof)
        self.assertEqual(value["backEdge"]["to"], value["header"])

    def assertUnknown(self, value):
        self.assertFalse(value["complete"])
        self.assertTrue(value["reasons"])
        self.assertEqual(value["status"], "unknown")
        self.assertEqual(value["evidence"], [])
        for key in ("proof", "bounded", "header", "backEdge", "exitEdge"):
            self.assertIsNone(value[key])

    def test_guard_normalization_and_translation(self):
        for body in (
            "n=8\n@while -1 <= (n): n=n-(+2)",
            "n=-2\n@while 8 > n: n=(+3)+(n)",
            "n=1\n@while n<5:\n    pass\n    n=n-(-2)\n    pass",
        ):
            with self.subTest(body=body):
                self.assertProof(_fact(body), "bounded", "descending-rank")
        for body in (
            "int n; n=0; @while(n<7) ++n;",
            "int n=2; @for(;n<7;n+=2) {}",
            "int n=2; @for(n=0;n<7;) n=2+n;",
            "@for(int n=9;0<=n;) {n--;} ",
        ):
            with self.subTest(body=body):
                self.assertProof(_fact(body, "java"), "bounded", "descending-rank")

    def test_invariants_and_single_transition(self):
        self.assertProof(_fact("n=2\n@while n==2: n+=1"), "bounded", "single-transition")
        self.assertProof(_fact("n=3\n@while 3==n: n-=0"), "persistent", "fixed-guard")
        self.assertProof(_fact("n=3\n@while n>=2: n+=5"), "persistent", "outward-invariant")
        self.assertProof(_fact("n=-4\n@while n!=0: n-=2"), "persistent", "outward-invariant")
        self.assertProof(_fact("n=4\n@while n!=-1: n-=2"), "persistent", "residue-invariant")
        self.assertProof(_fact("n=4\n@while -2!=n: n-=2"), "bounded", "exact-hit")

    def test_far_bound_does_not_require_unrolling(self):
        start = 9007199254740991
        body = f"n=-{start}\n@while n<={start}: n+=1"
        self.assertProof(_fact(body), "bounded", "descending-rank")
        self.assertUnknown(_fact(f"n=0\n@while n<{start + 1}: n+=1"))

    def test_empty_java_cycles_have_real_self_edges(self):
        for body, label in (("@for(;;){}", "next"), ("@while(true){}", "true")):
            value = _fact(body, "java")
            self.assertProof(value, "persistent", "fixed-guard")
            self.assertEqual(value["backEdge"], {"from": value["header"],
                                                   "to": value["header"], "kind": label})
            self.assertEqual(value["exitEdge"] is None, label == "next")
        self.assertProof(_fact("int n=1; @while(n<1);", "java"), "bounded", "false-guard")

    def test_last_java_update_includes_the_overshoot(self):
        for body in (
            "int n=-2147483647; @while(n>=-2147483647){n--;}",
            "int n=2147483645; @while(n<2147483646){n+=2;}",
        ):
            self.assertProof(_fact(body, "java"), "bounded", "descending-rank")
        for body in (
            "int n=-2147483647; @while(n>=-2147483647){n-=2;}",
            "int n=2147483645; @while(n<2147483646){n+=3;}",
            "int n=2147483647; @while(n==2147483647){n++;}",
            "int n=7; @while(n!=2){n-=2;}",
            "int n=7; @while(n>2){n+=2;}",
        ):
            with self.subTest(body=body):
                self.assertUnknown(_fact(body, "java"))

    def test_last_entry_definition_must_be_unique(self):
        for body in (
            "if wide: n=1\n@while n<7:n+=1",
            "if wide: n=1\nelse: n=2\n@while n<7:n+=1",
            "n=0\nif wide: n=2\n@while n<7:n+=1",
            "global n\nn=0\n@while n<7:n+=1",
            "n=0\nget=lambda: n\nn=1\n@while n<7:n+=1",
            "wide=0\n@while wide<7:wide+=1",
            "return\nn=0\n@while n<7:n+=1",
        ):
            with self.subTest(body=body):
                self.assertUnknown(_fact(body))
        self.assertProof(_fact("n=1\nn=9\n@while n<7:n+=1"), "bounded", "false-guard")

    def test_original_java_storage_and_raw_syntax(self):
        for declaration in ("short", "Integer", "long", "var", "final int", "double"):
            with self.subTest(declaration=declaration):
                self.assertUnknown(_fact(declaration + " n=1; @while(n<7){n++;}", "java"))
        for body in (
            "int n=(int)1; @while(n<3){n++;}",
            "int n=1; @while((long)n<3){n++;}",
            "int n=1; @while(n<3){n=(int)(n+1);}",
            "int n=1; @while(n<3){n+=1L;}",
            "int n=1; @while(n++<3){}",
            "int n; @for(paint(),n=1;n<3;n++){}",
            "@for(int n=1,m=0;n<3;n++,m++){}",
            "int n=1; @while(n<3){int m=3; m++;}",
            "int n=1; @while(n<3){n++;n--;}",
        ):
            with self.subTest(body=body):
                self.assertUnknown(_fact(body, "java"))

    def test_unknown_for_dynamic_tests_and_non_translations(self):
        for guard in ("1<n<5", "n<5 and wide", "n<limit", "n<5.0", "ready()", "n!=True"):
            with self.subTest(guard=guard):
                self.assertUnknown(_fact(f"n=1\n@while {guard}: n+=1"))
        for update in ("n=3-n", "n*=1", "n+=False", "n=n+wide", "n=other=n+1",
                       "n=(other:=n+1)", "n=n+1 if wide else n", "n+=scale()", "wide+=1"):
            with self.subTest(update=update):
                self.assertUnknown(_fact("n=1\n@while n<5: " + update))

    def test_transfers_effects_and_exceptional_control(self):
        for body in (
            "@while True: raise ValueError()",
            "@while True: break",
            "@while True: continue",
            "@while True: return",
            "@while True:\n    if wide: pass",
            "@while True:\n    while True: pass",
            "@while False: paint()",
            "@while False: pass\nelse: pass",
            "try:\n    @while True: pass\nfinally: pass",
        ):
            with self.subTest(body=body):
                self.assertUnknown(_fact(body))
        for body in (
            "int n=1; @while(n<5){n++; throw new Error();}",
            "int n=1; @while(n<5){try{n++;}finally{}}",
            "int n=1; @while(n<5){n++; if(wide)break;}",
            "int n=1; @while(n<5){n++; if(wide)continue;}",
            "@for(paint();;){}",
        ):
            with self.subTest(body=body):
                self.assertUnknown(_fact(body, "java"))

    def test_selection_one_loop_or_innermost(self):
        only = "n=0\nwhile n<7:\n    @n+=1"
        self.assertEqual(_fact(only), _fact(only, unit=True))
        self.assertUnknown(_fact("@n=0\nwhile n<7: n+=1"))
        two = "while False: pass\n@while True: pass"
        self.assertProof(_fact(two), "persistent", "fixed-guard")
        self.assertUnknown(_fact(two, unit=True))
        self.assertProof(_fact("while True:\n    @while False: pass"), "bounded", "false-guard")
        self.assertUnknown(_fact("@pass", unit=True))

    def test_limits_and_unsupported_scope(self):
        value = _fact("@while True:\n    " + "\n    ".join(["pass"] * 33))
        self.assertUnknown(value)
        self.assertIn("limit", value["reasons"][0])
        for file, src, col in (("tile.py", "while True: pass", 1),
                               ("tile.js", "function draw(){while(true){}}", 17)):
            view = Inspector({file: src})
            self.assertUnknown(view.at_position(file, 1, col, facts="loops")["facts"]["loops"])

    def test_source_loader_rejections_keep_the_inspector_contract(self):
        for value in (_fact("n=0\n@while n<3: n+="),
                      _fact("@while(true){ //\\u000a break;\n}", "java")):
            self.assertFalse(value["complete"])
            self.assertTrue(value["reasons"])
            self.assertIsNone(value.get("proof"))

    def test_locations_are_detached_utf8_offsets_without_values(self):
        body = "# 窗格\nhiddenIndex=7139713\n@while hiddenIndex>1:\n    hiddenIndex-=3"
        view, point = _query(body)
        value = view.at_position(*point, facts="loops")["facts"]["loops"]
        self.assertProof(value, "bounded", "descending-rank")
        self.assertEqual([p["role"] for p in value["evidence"]],
                         ["loop", "guard", "initialization", "update"])
        text = json.dumps(value)
        for secret in ("hiddenIndex", "7139713", "view.py", "2379904"):
            self.assertNotIn(secret, text)
        source = _source(body, "py").replace("@", "").encode()
        self.assertEqual(value["evidence"][0]["byteOffset"]["start"], source.index(b"while"))
        value["exitEdge"].clear()
        value["evidence"].clear()
        self.assertEqual(view.at_position(*point, facts="loops")["facts"]["loops"], json.loads(text))
