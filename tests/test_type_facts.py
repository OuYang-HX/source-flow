"""Bounded expression and declaration facts in synthetic layout code."""
import json
import unittest

from jstring import Evaluator
from jstring.direct_calls import DirectCalls
from jstring.structure import enclosing
from jstring.type_facts import TypeFacts
from jstring.typed_calls import TypedCalls
from tests.test_direct_calls import locate


def analyze(file, source, expression, *, unit=False, extra=None):
    ev = Evaluator({file: source, **(extra or {})})
    node = locate(ev, file, expression)
    return TypedCalls(ev).types.describe(file, enclosing(node) if unit else node)


class TypeFactsTests(unittest.TestCase):
    def known(self, fact, token):
        self.assertTrue(fact["complete"], fact)
        self.assertEqual(fact["type"], token)
        self.assertTrue(fact["evidence"])
        for step in fact["evidence"]:
            self.assertEqual(set(step), {"file", "role", "line", "byteOffset"})
        self.assertEqual(json.loads(json.dumps(fact)), fact)

    def test_local_aliases_and_annotations(self):
        cases = {
            "java": ("class Page {int draw(int w){var x=w; var copy=x; return copy;}}", "int"),
            "py": ("def draw():\n    x=4\n    copy=x\n    return copy", "int"),
            "js": ("function draw(){const x=4;const copy=x;return copy;}", "number"),
            "go": ("package ui\nfunc draw(w int)int{x:=w; copy:=x; return copy}", "int"),
            "rs": ("fn draw(w:i32)->i32{let x=w; let copy=x; copy}", "i32"),
            "c": ("int draw(int w){const int x=w; int copy=x;return copy;}", "int"),
            "cpp": ("int draw(int w){auto x=w; auto copy=x;return copy;}", "int"),
        }
        for ext in ("ts", "tsx", "ets"):
            cases[ext] = ("function draw(w:number):number{const x=w;const copy=x;return copy;}", "number")
        for ext, (code, token) in cases.items():
            with self.subTest(ext=ext):
                self.known(analyze("p." + ext, code, "copy"), token)
                fact = analyze("p." + ext, code, "copy", unit=True)
                self.assertTrue(fact["complete"], fact)
                self.assertEqual(fact["kind"], "bindings")
                self.known(fact["bindings"][-1], token)
                self.known(fact["returnType"], token)
                self.assertNotIn("copy", json.dumps(fact))

    def test_same_file_custom_declarations_and_construction(self):
        cases = {
            "java": "class SecretPanel {} class Page {SecretPanel make(){var p=new SecretPanel();return p;}}",
            "ts": "class SecretPanel {} function make(){const p=new SecretPanel();return p;}",
            "js": "class SecretPanel {} function make(){const p=new SecretPanel();return p;}",
            "go": "package ui\ntype SecretPanel struct{}\nfunc makePanel()SecretPanel{p:=SecretPanel{};return p}",
            "rs": "struct SecretPanel{} fn make()->SecretPanel{let p=SecretPanel{};p}",
            "cpp": "class SecretPanel {}; SecretPanel make(){auto p=SecretPanel{};return p;}",
            "c": "struct SecretPanel {int width;}; struct SecretPanel draw(struct SecretPanel p){return p;}",
        }
        for ext, source in cases.items():
            with self.subTest(ext=ext):
                fact = analyze("p." + ext, source, "p")
                self.known(fact, "custom")
                self.assertIn("class", [step["role"] for step in fact["evidence"]])
                self.assertNotIn("SecretPanel", json.dumps(fact))

    def test_source_type_aliases(self):
        cases = {
            "ts": ("type Size=number; function draw(n:Size){return n;}", "number"),
            "go": ("package ui\ntype Size = int\nfunc draw(n Size) int{return n}", "int"),
            "rs": ("type Size = i32; fn draw(n:Size)->i32{n}", "i32"),
            "c": ("typedef int Size; int draw(Size n){return n;}", "int"),
            "cpp": ("using Size=int; int draw(Size n){return n;}", "int"),
        }
        for ext, (source, token) in cases.items():
            with self.subTest(ext=ext):
                fact = analyze("p." + ext, source, "n")
                self.known(fact, token)
                self.assertIn("alias", [step["role"] for step in fact["evidence"]])

    def test_cross_file_returns_and_updated_snapshots(self):
        sources = {
            "Page.java": "class Page {int draw(){var width=Layout.size();return width;}}",
            "Layout.java": "class Layout {static int size(){return 17;}}",
        }
        ev = Evaluator(sources)
        index = TypedCalls(ev)
        node = locate(ev, "Page.java", "width")
        data = index.types.describe("Page.java", node)
        self.known(data, "int")
        self.assertEqual(data["evidence"][-1]["file"], "Layout.java")
        data["evidence"][0]["file"] = "changed"
        self.assertEqual(index.types.describe("Page.java", node)["evidence"][0]["file"], "Page.java")
        ev2 = ev.updated({**sources, "Layout.java": "class Layout {static long size(){return 17L;}}"})
        self.known(TypedCalls(ev2).types.describe("Page.java", node), "long")
        self.known(index.types.describe("Page.java", node), "int")
        with self.assertRaises(ValueError):
            TypeFacts(ev2, index)
        self.assertFalse(index.types.describe("Layout.java", node)["complete"])
        self.assertFalse(index.types.describe("Page.java", locate(Evaluator(sources), "Page.java", "width"))["complete"])

    def test_python_annotation_remains_a_hint(self):
        source = "def scale(width:int)->int: return width\ndef draw(): return scale(True)"
        for expr in ("width", "scale(True)"):
            fact = analyze("p.py", source, expr)
            self.assertFalse(fact["complete"], fact)
            self.assertEqual(fact["type"], "int")
            self.assertIn("annotation", fact["reasons"][0])
        self.known(analyze("p.py", "def draw():\n    n=4\n    return n+2", "n+2"), "int")

    def test_incomplete_or_conflicting_package_context(self):
        go = "package ui\nfunc draw(width int)int{return width}"
        data = analyze("p.go", go, "width", extra={"other.go": "package ui\ntype int struct{}"})
        self.assertFalse(data["complete"], data)
        page = "class Box{} class Page{Box draw(Box box){return box;}}"
        data = analyze("Page.java", page, "box", extra={"Other.java": "class Box {"})
        self.assertFalse(data["complete"], data)

    def test_no_raw_literals_or_names(self):
        src = 'class Page {String draw(){var secret="private layout";return secret;}}'
        fact = analyze("Page.java", src, "secret")
        self.known(fact, "java.lang.String")
        self.assertNotIn("private layout", json.dumps(fact))
        self.assertNotIn("secret", json.dumps(fact))

    def test_unknown_or_ambiguous_is_incomplete(self):
        cases = [
            ("java", "class Page {int draw(int[] v){return v[0];}}", "v"),
            ("ts", "type Size=Size; function draw(n:Size){return n;}", "n"),
            ("ts", "function draw(n:number|string){return n;}", "n"),
            ("js", "class Panel{} Panel=Other; function draw(){return new Panel();}", "new Panel()"),
            ("js", "class Panel{} function draw(Panel){return new Panel();}", "new Panel()"),
            ("js", "function draw(){let n=1;n=true;return n;}", "n"),
            ("py", "def draw():\n    n=1\n    n=False\n    return n", "n"),
            ("py", "def draw(n): return n", "n"),
            ("go", "package ui\ntype int struct{}\nfunc draw(n int)int{return n}", "n"),
            ("rs", "fn draw(n:Unknown)->Unknown{n}", "n"),
            ("c", "int draw(int *n){return *n;}", "n"),
            ("cpp", "int draw(int &n){return n;}", "n"),
            ("sql", "SELECT 2", "2"),
        ]
        for ext, source, expr in cases:
            with self.subTest(source=source):
                fact = analyze("p." + ext, source, expr)
                self.assertFalse(fact["complete"], fact)
                self.assertTrue(fact["reasons"])

    def test_bounded_depth_binding_count_and_provider_failure(self):
        source = "function draw(){const n0=1;" + "".join(
            f"const n{i}=n{i-1};" for i in range(1, 73)) + "return n72;}"
        fact = analyze("p.js", source, "n72")
        self.assertFalse(fact["complete"])
        self.assertIn("limit", fact["reasons"][0])
        unit = analyze("p.js", source, "n72", unit=True)
        self.assertFalse(unit["complete"])
        self.assertEqual(len(unit["bindings"]), 64)
        ev = Evaluator({"p.js": source})

        def fail(unit, lang):
            raise ValueError("private detail")

        fact = TypeFacts(ev, DirectCalls(ev), unit_for=fail).describe("p.js", locate(ev, "p.js", "n0"))
        self.assertFalse(fact["complete"])
        self.assertNotIn("private detail", json.dumps(fact))
