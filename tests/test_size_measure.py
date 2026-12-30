"""Static storage measurements of classroom declarations. Never run the fragments."""
import json
import unittest

from evaluation.quality import size_measure as protocol
from jstring import Inspector
from jstring.data_models import DataModelContract
from jstring.dataflow import DataFlow
from jstring.size_measure import describe
from jstring.structure import enclosing
from jstring.typed_calls import TypedCalls


_MODELS = ("ILP32", "LP64", "LLP64")


def _select(layout, expr="sizeof(tile)", lang="c", extra=None):
    file = "Canvas." + lang
    prefix, suffix = layout.split("@")
    source = prefix + expr + suffix
    view = Inspector({file: source, **(extra or {})})
    ev = view.evaluator
    start = len(prefix.encode())
    node = ev.exact_node(file, start, start + len(expr.encode()))
    if node is None:
        raise AssertionError("expected an exact node")
    unit = view._unit(enclosing(node), ev.language_of(file))
    return DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit), file, node, unit


def _measure(args, models=_MODELS):
    return describe(*args, contract=DataModelContract(args[1], args[2], models))


def _span(site):
    return site["byteOffset"]["start"], site["byteOffset"]["end"]


class SizeMeasureTests(unittest.TestCase):
    def widths(self, fact, kind, origin, expected):
        self.assertTrue(fact["complete"], fact)
        self.assertEqual((fact["objectKind"], fact["origin"]), (kind, origin))
        self.assertEqual(fact["reasons"], [])
        self.assertEqual(fact["values"], [dict(model=m, bytes=b) for m, b in zip(_MODELS, expected, strict=True)])

    def unknown(self, fact):
        self.assertFalse(fact["complete"], fact)
        self.assertTrue(fact["reasons"])
        self.assertEqual((fact["objectKind"], fact["origin"]), ("unknown", "unknown"))
        for key in ("operand", "declaration", "baseType", "pointerDepth"):
            self.assertIsNone(fact[key])
        for key in ("values", "assumptions", "extents", "declaredExtents"):
            self.assertEqual(fact[key], [])
        self.assertNotIn("tile", json.dumps(fact))

    def test_parameter_adjusts_outermost_dimension_only(self):
        for lang in ("c", "cpp"):
            for star in ("", "*"):
                for bound in ("", "9"):
                    args = _select(f"int draw(unsigned short {star}tile[{bound}][7][2]){{return @;}}",
                                   "sizeof ((tile))", lang)
                    fact = _measure(args)
                    self.widths(fact, "pointer", "adjusted-parameter", (4, 8, 8))
                    self.assertEqual(fact["declaredExtents"], [9 if bound else None, 7, 2])
                    self.assertEqual(fact["extents"], [7, 2])
                    self.assertEqual(fact["pointerDepth"], 2 if star else 1)
                    self.assertIn("void *", fact["assumptions"][-1])

    def test_inner_scope_and_utf8_evidence(self):
        for lang in ("c", "cpp"):
            layout = "// 画幅\r\nint draw(long tile){\r\n {short *ink, *tile[3][4];\r\n return @;} }"
            args = _select(layout, "sizeof ((tile))", lang)
            fact = _measure(args)
            self.widths(fact, "array", "local", (48, 96, 96))
            self.assertEqual(fact["pointerDepth"], 1)
            self.assertEqual(fact["extents"], [3, 4])
            for key, line in (("declaration", 3), ("operand", 4)):
                site = fact[key]
                self.assertEqual(site["line"], line)
                self.assertEqual(site["file"], args[1])
                start, end = _span(site)
                self.assertEqual(args[0].ev._data[args[1]][start:end], b"tile")
            self.assertEqual(_span(fact)[0], len(layout.split("@")[0].encode()))
            self.assertNotIn("tile", json.dumps(fact))

    def test_end_of_inner_scope_and_declaration_point(self):
        for lang in ("c", "cpp"):
            args = _select("long draw(long tile){ {char tile[6];} return @; }", lang=lang)
            self.widths(_measure(args), "scalar", "parameter", (4, 8, 4))
            args = _select("long draw(int tile[6]){{long n = @; char tile[7]; return n;}}", lang=lang)
            self.widths(_measure(args), "pointer", "adjusted-parameter", (4, 8, 8))
            args = _select("int draw(void){unsigned short tile = @; return tile;}", lang=lang)
            self.widths(_measure(args), "scalar", "local", (2, 2, 2))
            self.unknown(_measure(_select("int draw(void){long span = @, tile; return span;}", lang=lang)))

    def test_type_id_and_pointer_qualifiers(self):
        for lang in ("c", "cpp"):
            layout = "int draw(void){return @;}"
            for spelling, kind, expected in (
                    ("signed char", "scalar", (1, 1, 1)),
                    ("unsigned short int[11]", "array", (22, 22, 22)),
                    ("long *const *", "pointer", (4, 8, 8)),
                    ("void *[9]", "array", (36, 72, 72))):
                args = _select(layout, "sizeof(" + spelling + ")", lang)
                fact = _measure(args)
                self.widths(fact, kind, "type", expected)
                self.assertIsNone(fact["declaration"])
                start, end = _span(fact["operand"])
                self.assertEqual(args[0].ev._data[args[1]][start:end].decode(), spelling)

    def test_no_default_abi_and_missing_width(self):
        args = _select("int draw(void){const double tile=0;return @;}")
        shape = describe(*args)
        self.assertTrue(shape["complete"])
        self.assertEqual(shape["baseType"], "double")
        self.assertEqual(shape["values"], [])
        self.unknown(_measure(args))
        args = _select("int draw(double *tile){return @;}", "sizeof tile")
        self.widths(_measure(args), "pointer", "parameter", (4, 8, 8))
        self.assertEqual(_measure(args, ("LP64",))["values"], [dict(model="LP64", bytes=8)])
        self.assertEqual(describe(*args)["values"], [])
        self.assertEqual(_measure(args, ("LLP64", "ILP32"))["values"],
                         [dict(model="LLP64", bytes=8), dict(model="ILP32", bytes=4)])

    def test_model_contract_and_snapshot_identity(self):
        layout = "int draw(void){char tile[8];return @;}"
        args = _select(layout)
        other = _select(layout)
        for models in ((), ("LP64", "LP64"), list(_MODELS), ("native",), (True,), (None,)):
            self.unknown(_measure(args, models))
        for req in (DataModelContract("Other.c", args[2], _MODELS),
                    DataModelContract(args[1], other[2], _MODELS), {"models": _MODELS}):
            self.unknown(describe(*args, contract=req))
        self.unknown(describe(*args[:3], other[3]))
        self.unknown(describe(other[0], *args[1:]))
        self.unknown(describe(*_select(layout, extra={"More.c": "int tone;"})))

    def test_scope_spelling_and_bound_limits(self):
        for layout in (
            "int draw(int n, int tile[n]){return @;}",
            "int draw(int tile[const 5]){return @;}",
            "int draw(void){int tile[1+2];return @;}",
            "int draw(void){int tile[010];return @;}",
            "int draw(void){int tile[65536];return @;}",
            "int draw(void){int tile[1025][1024];return @;}",
            "int draw(void){int tile[1][1][1][1][1][1][1][1][1];return @;}",
            "int draw(void){int (*tile)[8];return @;}",
            "int draw(void){int (*tile)(void);return @;}",
            "int draw(void){struct Shape {int width;} tile;return @;}",
            "int draw(void){int tile;long tile;return @;}",
            "#define MARK 1\nint draw(void){int tile;return @;}",
            " " * 16384 + "int draw(void){int tile;return @;}",
        ):
            with self.subTest(prefix=layout[:50]):
                self.unknown(describe(*_select(layout)))
        for layout in ("template<class T> int draw(T tile){return @;}",
                       "int draw(int (&tile)[4]){return @;}",
                       "int draw(void){using Tone = long; Tone tile;return @;}"):
            self.unknown(describe(*_select(layout, lang="cpp")))
        for expr in ("tile", "sizeof(*tile)", "sizeof(tile[0])", "sizeof(tile+1)", "sizeof(void)"):
            self.unknown(describe(*_select("int draw(int *tile){return @;}", expr)))

    def test_preprocessing_names_and_type_operand_scope(self):
        for lang in ("c", "cpp"):
            for reserved in ("__LINE__", "__FILE__", "_Layout"):
                args = _select(f"int draw(void){{int {reserved}; return @;}}", f"sizeof({reserved})", lang)
                self.unknown(_measure(args))
            for layout in ("int draw(int n, int tile[n]){return @;}",
                           "int draw(int first, ...){return @;}",
                           "int draw(void){int __DATE__;return @;}"):
                self.unknown(_measure(_select(layout, "sizeof(long)", lang)))

    def test_explicit_array_bound_independent_of_initializer(self):
        for lang in ("c", "cpp"):
            layout = 'int draw(void){char tile[15] = "January";return @;}'
            self.widths(_measure(_select(layout, lang=lang)), "array", "local", (15, 15, 15))
            self.unknown(_measure(_select(layout.replace("15", ""), lang=lang)))
            self.unknown(_measure(_select(layout, 'sizeof("January")', lang)))

    def test_registered_labels_and_scorer(self):
        q, y = protocol.freeze()
        self.assertEqual((protocol.digest(q), protocol.digest(y)), (protocol.INPUTS, protocol.LABELS))
        self.assertEqual(len(q), 400)
        row = next(label for label in y if label.get("origin") == "adjusted-parameter")
        fact = dict(row, kind="size-measure", reasons=[])
        self.assertEqual(protocol._check(row, fact), "correct")
        fact["pointerDepth"] = True
        self.assertEqual(protocol._check(row, fact), "wrong-pointerDepth")
        with self.assertRaises(ValueError):
            protocol.score(y, dict(inputs=protocol.INPUTS, rows=[], baseline=False))


if __name__ == "__main__":
    unittest.main()
