"""Small independent checks on primitive positions and external interval anchors."""
from dataclasses import replace
import json
import unittest

from jstring import Inspector
from jstring.arguments import IntegerRange, check_range, describe
from jstring.dataflow import DataFlow
from jstring.structure import enclosing
from jstring.typed_calls import TypedCalls


def _site(ext, marked, *, extra=None):
    before, call, after = marked.split("§")
    file = "Layout." + ext
    view = Inspector({file: before + call + after, **(extra or {})})
    ev = view.evaluator
    start = len(before.encode())
    node = ev.exact_node(file, start, start + len(call.encode()))
    if node is None:
        raise AssertionError("teaching call needs an exact span")
    unit = view._unit(enclosing(node), ev.language_of(file))
    flow = DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit)
    return view, flow, file, node, unit


def _document(site, lo, hi, index=0):
    _, flow, file, node, _ = site
    resolved = flow.resolver.resolve(file, node)
    return IntegerRange(file, resolved.unit, resolved.params[index], lo, hi)


def _range(site, document=None):
    view, _, file, node, _ = site
    return check_range(view, file, node, document)


class ArgumentsTest(unittest.TestCase):
    def assert_open(self, fact):
        self.assertFalse(fact["complete"])
        self.assertTrue(fact["reasons"])
        self.assertEqual(fact["status"], "unknown")
        self.assertFalse(fact.get("arguments"))
        for key in ("target", "call", "index", "parameter", "argument"):
            self.assertIsNone(fact.get(key))

    def test_java_widening_and_narrowing(self):
        site = _site("java", "class Layout {static int width(double p, byte q){return 2;}"
                     "static int mainRow(long x){return §width(x, 2)§;}}")
        result = describe(*site[1:])
        self.assertEqual(result["status"], "incompatible")
        self.assertEqual([(r["actual"], r["expected"], r["relation"]) for r in result["arguments"]],
                         [("long", "double", "widening"), ("int", "byte", "mismatch")])

    def test_java_ambiguous_and_nonprimitive(self):
        for signature in (
            "static int size(int n){return 1;} static int size(){return 1;}",
            "static int size(int n[]){return 2;}",
            "static int size(int[] n){return 2;}",
            "static int size(Integer n){return 2;}",
            "static <T> int size(int n){return 2;}",
            "int size(int n){return 2;}",
        ):
            with self.subTest(signature=signature):
                site = _site("java", "class Layout {" + signature + "static int mainRow(){return §size(3)§;}}")
                self.assert_open(describe(*site[1:]))

    def test_go_typed_aliases_and_context(self):
        site = _site("go", "package ui\nfunc grid(i, j byte, k rune) int{return 2}\n"
                     "func draw(row uint8, col int32) int{return §grid(row, 255, col)§}\n")
        result = describe(*site[1:])
        self.assertEqual(result["status"], "compatible")
        self.assertEqual([r["relation"] for r in result["arguments"]], ["identity", "context", "identity"])
        for syntax in ("-1", "256", "uint8(3)", "2 + 1"):
            site = _site("go", "package ui\nfunc grid(i byte) int{return 2}\n"
                         f"func draw() int{{return §grid({syntax})§}}\n")
            self.assert_open(describe(*site[1:]))

    def test_go_shadowing(self):
        for code in (
            "func draw(false int) int{return §grid(false)§}",
            "func draw(grid func(bool) int) int{return §grid(true)§}",
            "func bool() int{return 0}\nfunc draw() int{return §grid(true)§}",
        ):
            site = _site("go", "package ui\nfunc grid(i bool) int{return 1}\n" + code + "\n")
            self.assert_open(describe(*site[1:]))

    def test_rust_signed_context(self):
        for token, arg in (("i8", "-128"), ("i8", "127"), ("u8", "0")):
            site = _site("rs", f"fn row(n:{token})->i32{{1}} fn width()->i32{{§row({arg})§}}")
            self.assertEqual(describe(*site[1:])["status"], "compatible")
            self.assertEqual(_range(site, _document(site, -128, 127))["status"], "within")
        for token, arg in (("i8", "-129"), ("u8", "-0"), ("u8", "256"), ("u8", "1u8"), ("f32", "3")):
            site = _site("rs", f"fn row(n:{token})->i32{{1}} fn width()->i32{{§row({arg})§}}")
            self.assert_open(describe(*site[1:]))
            self.assert_open(_range(site, _document(site, 0, 2)))

    def test_typescript_unsupported_operands_cancel_partial_mismatches(self):
        for arg in ("null", "undefined", "(4 as number)", "other()", "1 + 2", "...[2]", "true ? 1 : 2"):
            site = _site("ts", "function gap(a:string,b:number){return 1}\n"
                         "function row(){return §gap(false, " + arg + ")§}")
            self.assert_open(describe(*site[1:]))

    def test_ambiguous_scopes_and_default_arguments(self):
        for code in (
            "function gap(x:number){return 1} function gap(x:boolean){return 2} function row(){return §gap(2)§}",
            "function gap(x:number=1){return 1} function row(){return §gap(2)§}",
            "function gap(x?:number){return 1} function row(){return §gap(2)§}",
            "function gap(x:number){return 1} function row(gap:any){return §gap(2)§}",
            "function gap(x:number){return 1} function row(){let k=1;return §gap(k)§}",
            "function gap(x:number){return 1} function row(){return §gap(1)§+1}",
            "function gap(x:number){return 1} function row(){return §gap(1,2)§}",
        ):
            site = _site("ts", code)
            self.assert_open(describe(*site[1:]))

    def test_python_is_only_an_explicit_interval(self):
        site = _site("py", "def col(x): return 2\ndef row(): return §col(-6)§\n")
        self.assert_open(describe(*site[1:]))
        self.assertEqual(_range(site, _document(site, -6, -6))["status"], "within")
        self.assertEqual(_range(site, _document(site, -5, 2))["status"], "outside")
        for code in (
            "def col(x: int): return 2\ndef row(): return §col(4)§\n",
            "def col(x): return 2\ndef row(): return §col(False)§\n",
            "def col(x): return 2\ndef row(): return §col(4.0)§\n",
        ):
            site = _site("py", code)
            self.assert_open(describe(*site[1:]))
            self.assert_open(_range(site, _document(site, 1, 3)))

    def test_one_position_and_snapshot(self):
        marked = "function grid(a:number,b:number){return 2}\nfunction row(){return §grid(4, 12)§}"
        site = _site("ts", marked)
        original = _document(site, 1, 10)
        self.assertEqual(_range(site, original)["status"], "within")
        second = _range(site, _document(site, 1, 10, index=1))
        self.assertEqual((second["index"], second["status"]), (1, "outside"))
        self.assertEqual(second["argument"], describe(*site[1:])["arguments"][1]["argument"])
        foreign = _document(_site("ts", marked), 1, 10)
        for document in (None, foreign, replace(original, target=foreign.target),
                         replace(original, parameter=foreign.parameter), replace(original, parameter=site[3]),
                         replace(original, file="NotHere.ts"), replace(original, minimum=True),
                         replace(original, minimum=11), replace(original, maximum=1 << 53)):
            self.assert_open(_range(site, document))
        self.assert_open(_range(_site("ts", marked.replace("12", "11")), original))

    def test_interval_requires_complete_compatible_binding(self):
        code = ("class Layout {static int gap(int n, int count){return 1;} "
                "static int row(){return §gap(9, false)§;}}")
        site = _site("java", code)
        self.assertEqual(describe(*site[1:])["status"], "incompatible")
        self.assert_open(_range(site, _document(site, 0, 4)))
        site = _site("java", code.replace("false", "3"))
        view, _, file, node, _ = site
        doc = _document(site, 0, 4)
        self.assertEqual(view.at(file, *node.byte_range, facts="arity")["facts"]["arity"]["contract"],
                         "compatible")
        self.assertEqual(_range(site, doc)["status"], "outside")
        self.assert_open(_range(site, replace(doc, target=site[4].node)))
        self.assert_open(_range(site, replace(doc, parameter=node.child_by_field_name("arguments"))))

    def test_exact_decimal_limit(self):
        for ext, source in (
            ("ts", "function gap(n:number){return 2} function row(){return §gap(V)§}"),
            ("py", "def gap(n): return 2\ndef row(): return §gap(V)§\n"),
        ):
            upper = (1 << 53) - 1
            site = _site(ext, source.replace("V", str(upper)))
            self.assertEqual(_range(site, _document(site, 0, upper))["status"], "within")
            for raw in (str(upper + 1), "0x10", "1_000"):
                site = _site(ext, source.replace("V", raw))
                self.assert_open(_range(site, _document(site, 0, upper)))

    def test_utf8_positions_and_fresh_results(self):
        marked = ("// 排版\nfunction spacing(outer:number,inner:string){return 1}\n"
                  "function row(){return §spacing((325901), 'privateWord')§}")
        site = _site("ts", marked)
        result = describe(*site[1:])
        self.assertEqual(result["status"], "compatible")
        self.assertEqual(result["call"]["line"], 3)
        self.assertEqual(result["arguments"][1]["parameter"]["file"], "Layout.ts")
        self.assertEqual(result["arguments"][0]["argument"]["byteOffset"]["start"],
                         marked.replace("§", "").encode().index(b"(325901)"))
        contract = _document(site, 0, 234593)
        self.assertEqual(_range(site, contract)["status"], "outside")
        data = json.dumps([result, _range(site, contract)])
        for private in ("325901", "234593", "privateWord", "spacing", "outer"):
            self.assertNotIn(private, data)
        result["arguments"][0].clear()
        self.assertEqual(describe(*site[1:])["arguments"][0]["relation"], "identity")

    def test_budget_and_tree_guards(self):
        names = ",".join(f"x{i}:number" for i in range(17))
        args = ",".join("4" for _ in range(17))
        large = _site("ts", f"function a({names}){{return 2}} function b(){{return §a({args})§}}")
        self.assert_open(describe(*large[1:]))
        code = "function cell(x:number){return 2} function row(){return §cell(1)§}"
        many = _site("ts", code, extra={"Second.ts": "function cell(x:number){return 2}"})
        self.assert_open(describe(*many[1:]))
        site = _site("ts", code)
        _, flow, file, _, unit = site
        self.assert_open(describe(flow, file, _site("ts", code)[3], unit))
        self.assert_open(describe(flow, file, None, unit))
        self.assert_open(describe(flow, file, site[3], _site("ts", code)[4]))


if __name__ == "__main__":
    unittest.main()
