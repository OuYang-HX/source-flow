"""Small checks independent of the frozen, generated teaching table."""
import json
import unittest

from jstring import Inspector
from jstring.dataflow import DataFlow
from jstring.promotions import describe
from jstring.structure import enclosing
from jstring.typed_calls import TypedCalls


def _site(ext, marked):
    file = "Width." + ext
    before, expr, after = marked.split("@")
    view = Inspector({file: before + expr + after})
    ev = view.evaluator
    start = len(before.encode())
    node = ev.exact_node(file, start, start + len(expr.encode()))
    if node is None:
        raise AssertionError("expected a byte-exact teaching operation")
    unit = view._unit(enclosing(node), ev.language_of(file))
    return DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit), file, node, unit


class PromotionsTest(unittest.TestCase):
    def assert_open(self, result):
        self.assertEqual(result["kind"], "integer-promotions")
        self.assertFalse(result["complete"])
        self.assertTrue(result["reasons"])
        self.assertEqual(result["status"], "unknown")
        self.assertEqual(result["operands"], [])
        for key in ("expression", "operator", "model", "widths", "commonType", "resultType"):
            self.assertIsNone(result[key])

    def test_java_direct_binary_promotion(self):
        result = describe(*_site("java", "class Layout {long width(char a,long b){return @a - b@;}}"))
        self.assertEqual(result["commonType"], "long")
        self.assertEqual(result["widths"]["char"], 16)
        left, right = result["operands"]
        self.assertEqual((left["sourceType"], left["promotedType"], left["convertedType"]),
                         ("char", "long", "long"))
        self.assertTrue(left["promotionSignChange"])
        self.assertFalse(left["conversionSignChange"])
        self.assertTrue(left["signednessChanged"])
        self.assertTrue(left["rangePreserved"])
        self.assertIsNone(left["constantPreserved"])
        self.assertFalse(right["signednessChanged"])

    def test_comparison_keeps_distinct_result_type(self):
        for ext, source, common, actual in (
            ("c", "int row(signed x, unsigned y){return @x != y@;}", "unsigned int", "int"),
            ("cpp", "bool row(int x, unsigned y){return @x != y@;}", "unsigned int", "bool"),
            ("java", "class Row {boolean row(int x, byte y){return @x != y@;}}", "int", "boolean"),
        ):
            result = describe(*_site(ext, source))
            self.assertEqual((result["commonType"], result["resultType"]), (common, actual))
            self.assertEqual([x["convertedType"] for x in result["operands"]], [common, common])

    def test_portable_signedness_and_explicit_literal_value(self):
        for ext in ("c", "cpp"):
            for literal, preserved in (("(-5)", False), ("0", True), ("8", True)):
                site = _site(ext, "unsigned width(unsigned n){return @" + literal + " + n@;}")
                result = describe(*site)
                self.assertEqual(result["model"], "portable")
                self.assertIsNone(result["widths"])
                left, right = result["operands"]
                self.assertFalse(left["rangePreserved"])
                self.assertTrue(left["conversionSignChange"])
                self.assertIs(left["constantPreserved"], preserved)
                self.assertIsNone(right["constantPreserved"])

    def test_unsigned_short_changes_twice(self):
        site = _site("c", "unsigned width(unsigned short x, unsigned int y){return @x + y@;}")
        self.assert_open(describe(*site))
        compact = describe(*site, model="i16-l32-ll64")
        self.assertEqual(compact["widths"]["int"], 16)
        left = compact["operands"][0]
        self.assertEqual(left["promotedType"], "unsigned int")
        self.assertFalse(left["promotionSignChange"])
        self.assertFalse(left["conversionSignChange"])
        left = describe(*site, model="i32-l32-ll64")["operands"][0]
        self.assertEqual(left["promotedType"], "int")
        self.assertTrue(left["promotionSignChange"])
        self.assertTrue(left["conversionSignChange"])
        self.assertFalse(left["signednessChanged"])
        self.assertTrue(left["rangePreserved"])

    def test_greater_rank_does_not_determine_width(self):
        site = _site("cpp", "long width(unsigned int x, long y){return @x & y@;}")
        self.assert_open(describe(*site))
        narrow = describe(*site, model="i32-l32-ll64")
        self.assertEqual(narrow["commonType"], "unsigned long")
        self.assertFalse(narrow["operands"][1]["rangePreserved"])
        wide = describe(*site, model="i32-l64-ll64")
        self.assertEqual(wide["commonType"], "long")
        self.assertTrue(all(x["rangePreserved"] for x in wide["operands"]))
        self.assert_open(describe(*site))

    def test_portable_rank_only(self):
        for ext in ("c", "cpp"):
            site = _site(ext, "long long layout(const short int n, long long int m){return @m - n@;}")
            result = describe(*site)
            self.assertTrue(result["complete"])
            self.assertEqual(result["commonType"], "long long")
            self.assertEqual(result["operands"][1]["promotedType"], "int")
            site = _site(ext, "long long layout(unsigned long long a, long long b){return @a | b@;}")
            self.assertFalse(describe(*site)["operands"][1]["rangePreserved"])

    def test_simple_local_at_utf8_offsets(self):
        source = "/* 表格 */\nunsigned span(unsigned row){const short margin = -29835; return @margin ^ row@;}"
        for ext in ("c", "cpp"):
            result = describe(*_site(ext, source))
            left = result["operands"][0]
            self.assertEqual(left["sourceType"], "short")
            self.assertFalse(left["rangePreserved"])
            self.assertFalse(left["constantPreserved"])
            encoded = source.replace("@", "").encode()
            self.assertEqual(left["initializer"]["byteOffset"]["start"], encoded.index(b"-29835"))
            self.assertEqual(left["declaration"]["byteOffset"]["start"], encoded.index(b"margin"))
            self.assertEqual(left["expression"]["byteOffset"]["start"], encoded.rindex(b"margin"))
            self.assertEqual(left["expression"]["file"], "Width." + ext)
            self.assertEqual(left["expression"]["line"], 2)
            for term in ("margin", "row", "29835", "span"):
                self.assertNotIn(term, json.dumps(result))

    def test_initializer_requires_exact_storage(self):
        for ext, source in (
            ("cpp", "unsigned width(unsigned x){unsigned n=-1;return @n+x@;}"),
            ("c", "int width(int x){signed char n=128;return @n+x@;}"),
            ("c", "int width(int x){int n;return @n+x@;}"),
            ("cpp", "int width(int x){int n=3; n=4; return @n+x@;}"),
            ("java", "class Cell {long a(){int n=3L;return @n+2@;}}"),
            ("java", "class Cell {long a(){char n=-1;return @n+2@;}}"),
            ("java", "class Cell {long a(){byte n=128;return @n+2@;}}"),
        ):
            self.assert_open(describe(*_site(ext, source)))

    def test_native_boundaries_and_non_scalar_operands(self):
        for ext in ("c", "cpp"):
            for code in (
                "int width(char x){return @x - 3@;}",
                "int width(int *p){return @*p - 3@;}",
                "int width(int p[]){return @p[0] - 3@;}",
                "int width(int x){return @(x - 3) ^ 1@;}",
                "int width(int x){return @x >> 1@;}",
                "int width(int x){return @x % 3@;}",
                "int width(void){return @1U + -0U@;}",
                "int width(void){return @32768 + 1U@;}",
                "#define SPACE 2\nint width(int x){return @x + 1@;}",
            ):
                with self.subTest(ext=ext, code=code):
                    self.assert_open(describe(*_site(ext, code), model="i32-l64-ll64"))

    def test_native_spelled_types_and_suffixes(self):
        for ext in ("c", "cpp"):
            result = describe(*_site(ext, "int width(void){return @- 8LL + 2LLU@;}"))
            left, right = result["operands"]
            self.assertEqual((left["sourceType"], right["sourceType"]), ("long long", "unsigned long long"))
            self.assertFalse(left["constantPreserved"])
            self.assertTrue(right["constantPreserved"])
            self.assertEqual(result["commonType"], "unsigned long long")

    def test_foreign_nodes_and_invalid_models(self):
        source = "int size(int x){return @x + 2@;}"
        site = _site("c", source)
        flow, file, _, unit = site
        self.assert_open(describe(flow, file, _site("c", source)[2], unit))
        self.assert_open(describe(flow, file, None, unit))
        self.assert_open(describe(flow, file, site[2], _site("c", source)[3]))
        for model in (True, 32, {}, "system", "i16-l16-ll16"):
            self.assert_open(describe(*site, model=model))
        self.assert_open(describe(*_site("java", "class T{int cell(){return @1+1@;}}"), model="i32-l64-ll64"))

    def test_budget_and_fresh_outputs(self):
        args = ",".join(f"int n{i}" for i in range(17))
        self.assert_open(describe(*_site("c", f"int span({args}){{return @n0+n1@;}}")))
        site = _site("cpp", "unsigned span(unsigned i,unsigned j){return @i + j@;}")
        first = describe(*site, model="i32-l64-ll64")
        self.assertEqual(first["status"], "unchanged")
        first["widths"].clear()
        first["operands"].clear()
        second = describe(*site, model="i32-l64-ll64")
        self.assertEqual(second["widths"]["long"], 64)
        self.assertEqual(len(second["operands"]), 2)


if __name__ == "__main__":
    unittest.main()
