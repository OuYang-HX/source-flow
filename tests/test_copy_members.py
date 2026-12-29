"""C++ source only. No compiler, preprocessor, or class instantiation."""
import json
import unittest

from evaluation.quality import copy_members as protocol
from jstring import Inspector
from jstring.copy_members import describe
from jstring.dataflow import DataFlow
from jstring.structure import enclosing
from jstring.typed_calls import TypedCalls


def _select(source, text="Panel"):
    file = "Sketch.cpp"
    inspector = Inspector({file: source})
    ev = inspector.evaluator
    start = source.encode().index(text.encode())
    node = ev.exact_node(file, start, start + len(text.encode()))
    if node is None:
        raise AssertionError("expected an exact C++ node")
    unit = inspector._unit(enclosing(node), "cpp")
    return DataFlow(ev, TypedCalls(ev, unit_for=inspector._unit), inspector._unit), file, node, unit


def _query(*args):
    return describe(*_select(*args))


def _bytes(source, site):
    span = site["byteOffset"]
    return source.encode()[span["start"]:span["end"]].decode()


class CopyMemberTests(unittest.TestCase):
    def test_field_and_specifier_coordinates(self):
        record = "struct Panel {\n  int *tint, row, *ink;\n  static int *shared;\n  int *tone() const;\n}"
        source = "// 色板\n" + record + ";\n"
        result = _query(source, record)
        self.assertTrue(result["complete"])
        self.assertEqual(_bytes(source, result["record"]), record)
        self.assertEqual([_bytes(source, field) for field in result["pointers"]], ["tint", "ink"])
        self.assertEqual(_bytes(source, result["pointers"][1]["declaration"]), "int *tint, row, *ink;")
        self.assertEqual(result["pointers"][0]["line"], 3)
        for name in ("Panel", "shared", "tint", "ink"):
            self.assertNotIn(name, json.dumps(result))

    def test_top_level_const_and_reference_causes(self):
        for declaration, copy, assignment in (
                ("int const *shade;", "defaulted", "defaulted"),
                ("int *const shade = nullptr;", "defaulted", "deleted"),
                ("int *const *shade;", "defaulted", "defaulted"),
                ("int **const shade = nullptr;", "defaulted", "deleted"),
                ("int &shade;", "defaulted", "deleted"),
                ("int &&shade;", "deleted", "deleted")):
            with self.subTest(field=declaration):
                source = f"struct Panel {{ {declaration} }};"
                result = _query(source)
                self.assertTrue(result["complete"])
                self.assertEqual(result["copyConstructor"]["status"], copy)
                self.assertEqual(result["copyAssignment"]["status"], assignment)
                if assignment == "deleted":
                    self.assertEqual(_bytes(source, result["copyAssignment"]["causes"][0]), "shade")

    def test_explicit_default_and_declared_move(self):
        source = ("class Panel { int *shade; Panel(const Panel&) = default; "
                  "Panel(Panel&&) = delete; Panel &operator=(Panel&&) = default; };")
        result = _query(source)
        self.assertEqual(result["copyConstructor"]["status"], "defaulted")
        self.assertEqual(result["copyAssignment"]["form"], "implicit")
        self.assertEqual(result["copyAssignment"]["status"], "deleted")
        self.assertEqual([c["kind"] for c in result["copyAssignment"]["causes"]],
                         ["move-constructor", "move-assignment"])
        self.assertIsNone(result["copyAssignment"]["site"])
        self.assertEqual(_bytes(source, result["copyConstructor"]["site"]), "Panel(const Panel&) = default;")

    def test_deleted_despite_default_and_handwritten_despite_reference(self):
        src = ("struct Panel { int& tone; Panel(Panel const& p) : tone(p.tone) {} "
               "Panel& operator=(Panel const&) = default; };")
        result = _query(src)
        self.assertEqual(result["copyConstructor"]["form"], "handwritten")
        self.assertEqual(result["copyAssignment"]["form"], "defaulted")
        self.assertEqual(result["copyAssignment"]["status"], "deleted")
        body = _query(src.replace("= default;", "{ return *this; }"))
        self.assertEqual(body["copyAssignment"]["status"], "handwritten")
        self.assertEqual(body["copyAssignment"]["causes"], [])

    def test_incomplete_definition_and_unrelated_signatures(self):
        source = "struct Panel { int *ink; Panel(Panel&); Panel& operator=(int); };"
        result = _query(source)
        self.assertFalse(result["complete"])
        self.assertEqual(result["copyConstructor"]["form"], "declared")
        self.assertEqual(result["copyConstructor"]["status"], "unknown")
        self.assertEqual(_bytes(source, result["copyConstructor"]["site"]), "Panel(Panel&);")
        self.assertEqual(result["copyAssignment"]["form"], "implicit")
        self.assertEqual(_query(source.replace("Panel(Panel&);", "Panel(Panel&, int);"))
                         ["copyConstructor"]["form"], "implicit")

    def test_virtual_destructor_does_not_yield_derived_claims(self):
        prefix = "struct Canvas { virtual ~Canvas() = default; }; "
        for body in ("", "~Panel() {}", "~Panel() override = default;"):
            result = _query(prefix + "struct Panel: Canvas { int *ink; " + body + " };")
            self.assertFalse(result["complete"])
            self.assertIsNone(result["record"])
            self.assertEqual(result["pointers"], [])

    def test_unsupported_shapes_are_not_interpreted_as_absence(self):
        for source in (
                "struct Panel { int (*paint)(int); };",
                "struct Panel { int *ink; Panel(Panel&); Panel(const Panel&); };",
                "struct Panel { using Self = Panel; Self *ink; };",
                "struct Panel { Panel& operator=(const Panel&) const = default; };",
                "struct Panel { int *ink; template<typename U> Panel(U); };",
                "struct Panel { int *ink; }; struct Panel { int *paint; };",
                "#define PAINT int\nstruct Panel { PAINT *ink; };",
                "struct Panel { " + " ".join(f"int ink{i};" for i in range(129)) + " };"):
            with self.subTest(prefix=source[:40]):
                result = _query(source)
                self.assertFalse(result["complete"])
                self.assertTrue(result["reasons"])
                for key in ("copyConstructor", "copyAssignment"):
                    self.assertEqual(result[key]["form"], "unknown")
                    self.assertIsNone(result[key]["site"])

    def test_wrong_site_and_reparsed_tree(self):
        source = "struct Panel { int *ink; };"
        self.assertFalse(_query(source, "ink")["complete"])
        params = _select(source)
        other = _select(source)
        self.assertFalse(describe(*params[:2], other[2], params[3])["complete"])
        self.assertFalse(describe(*params[:3], other[3])["complete"])

    def test_incomplete_class_indirection_does_not_require_memberwise_copy(self):
        for source in ("struct Pixel; struct Panel { Pixel *first; };",
                       "struct Pixel { int hue; }; struct Panel { const Pixel *first = nullptr; };",
                       "struct Panel { struct Pixel *first; };"):
            answer = _query(source)
            self.assertTrue(answer["complete"])
            self.assertEqual(_bytes(source, answer["pointers"][0]), "first")
            self.assertEqual(answer["copyAssignment"]["status"], "defaulted")
        reference = _query("struct Cell; struct Panel { Cell &base; };")
        self.assertEqual(reference["copyAssignment"]["status"], "deleted")
        self.assertEqual(reference["pointers"], [])
        for source in ("struct Pixel { int x; }; struct Panel { Pixel first; };",
                       "using Brush = int(int); struct Panel { Brush *ink; };",
                       "using Brush = int; struct Panel { Brush *ink; };"):
            self.assertFalse(_query(source)["complete"])

    def test_variadic_boundary_and_static_constexpr(self):
        self.assertFalse(_query("struct Panel { int *ink; Panel(const Panel&, ...) = delete; };")["complete"])
        source = "struct Panel { int *tip; Panel(Panel const &, int bias = 1) = delete; };"
        self.assertEqual(_query(source)["copyConstructor"]["status"], "deleted")
        static = _query("struct Panel { int x; static inline constexpr int *first = nullptr; };")
        self.assertTrue(static["complete"])
        self.assertEqual(static["pointers"], [])
        self.assertEqual(static["copyAssignment"]["status"], "defaulted")

    def test_shared_causes_have_distinct_output_containers(self):
        answer = _query("struct Panel { Panel(Panel&&) = delete; };")
        answer["copyAssignment"]["causes"][0]["byteOffset"].clear()
        self.assertTrue(answer["copyConstructor"]["causes"][0]["byteOffset"])


class CopyProtocolTests(unittest.TestCase):
    def test_registration_and_negative_score_controls(self):
        queries, labels = protocol.freeze()
        self.assertEqual(protocol.digest(queries), protocol.INPUTS)
        self.assertEqual(protocol.digest(labels), protocol.LABELS)
        self.assertEqual(len(labels), 362)
        known = next(y for y in labels if y["complete"] and y["pointers"])
        response = dict(known, kind="copy-members", reasons=[])
        self.assertEqual(protocol._check(known, response), "correct")
        self.assertEqual(protocol._check(known, dict(response, pointers=[])), "wrong-pointers")
        self.assertEqual(protocol._check(known, dict(response, complete=False)), "unresolved")
