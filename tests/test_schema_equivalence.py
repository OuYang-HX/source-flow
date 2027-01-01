"""Drawing values checked both directly and through the review queue."""

from unittest import TestCase

from jstring.review_queue import select
from tests.test_value_schema import QUEUE, answer, page


class SchemaEquivalence(TestCase):
    def check_drawings(self, schema, *examples):
        for src, valid in examples:
            with self.subTest(src=src, schema=schema):
                self.assertIs(answer(src, schema)["valid"], valid)
                selected, *_ = select(page(src, schema), QUEUE)
                self.assertEqual(bool(selected), not valid)

    def test_const_object_keys_and_nested_values(self):
        schema = {"const": {"rim": {"ink": "red", "size": 1}, "dots": [2, None]}}
        self.check_drawings(schema,
            ("draw({dots:[2,null],rim:{size:1.0,ink:'red'}})", True),
            ("draw({dots:[2,null],rim:{size:1,ink:'tan'}})", False),
            ("draw({dots:[2,null],rim:{size:1,ink:'red'},extra:null})", False))

    def test_const_array_order(self):
        self.check_drawings({"const": [{"x": 1}, {"x": 2}]},
            ("draw([{x:1},{x:2}])", True),
            ("draw([{x:2},{x:1}])", False),
            ("draw([{x:1}])", False))

    def test_const_distinguishes_boolean_and_number(self):
        self.check_drawings({"const": [True, 0]},
            ("draw([true,0.0])", True), ("draw([1,0])", False), ("draw([true,false])", False))

    def test_enum_structural_membership(self):
        schema = {"enum": [None, {"ink": "blue", "tiles": [1, 2]}, ["gold", "red"]]}
        self.check_drawings(schema,
            ("draw(null)", True),
            ("draw({tiles:[1.0,2],ink:'blue'})", True),
            ("draw({tiles:[2,1],ink:'blue'})", False),
            ("draw(['red','gold'])", False))

    def test_enum_boolean_and_numeric_alternatives(self):
        self.check_drawings({"enum": [False, 1]},
            ("draw(false)", True), ("draw(1.0)", True),
            ("draw(0)", False), ("draw(true)", False))

    def test_unique_items_deep_copies(self):
        self.check_drawings({"uniqueItems": True},
            ("draw([{x:1,y:[2,3]},{y:[2,3],x:1.0}])", False),
            ("draw([{x:1,y:[2,3]},{y:[3,2],x:1}])", True),
            ("const dot={ink:'red'}; draw([dot,{ink:'tan'},dot])", False))

    def test_unique_items_scalar_kinds(self):
        self.check_drawings({"uniqueItems": True},
            ("draw([true,1,false,0,'1',null])", True),
            ("draw([1,2,1.0])", False), ("draw([null,null])", False))
        self.check_drawings({"uniqueItems": False}, ("draw([1,1])", True))

    def test_property_names_const(self):
        self.check_drawings({"propertyNames": {"const": "rim"}},
            ("draw({})", True), ("draw({rim:'edge'})", True),
            ("draw({ink:'rim'})", False), ("draw({rim:1,ink:1})", False))

    def test_property_names_enum_after_spread(self):
        schema = {"propertyNames": {"enum": ["ink", "pen"]}}
        self.check_drawings(schema,
            ("const a={ink:1}; draw({...a,pen:2})", True),
            ("const a={pad:1}; draw({...a,ink:2})", False))

    def test_inclusive_integer_interval(self):
        schema = {"type": "integer", "minimum": 2, "maximum": 4}
        self.check_drawings(schema,
            ("draw(1)", False), ("draw(2.0)", True), ("draw(3.5)", False),
            ("draw(4)", True), ("draw(5)", False))

    def test_exclusive_integer_interval(self):
        schema = {"type": "integer", "exclusiveMinimum": -2, "exclusiveMaximum": 2}
        self.check_drawings(schema,
            ("draw(-2)", False), ("draw(-1)", True), ("draw(0.0)", True),
            ("draw(2.0)", False), ("draw(3)", False))

    def test_integer_multiple(self):
        self.check_drawings({"type": "integer", "multipleOf": 3},
            ("draw(-6)", True), ("draw(0)", True), ("draw(6.0)", True),
            ("draw(7)", False), ("draw(3.5)", False))

    def test_numeric_constraints_apply_to_fractional_drawings(self):
        self.check_drawings({"minimum": 1, "exclusiveMaximum": 3},
            ("draw(0.5)", False), ("draw(2.5)", True), ("draw(3.5)", False))
        self.check_drawings({"multipleOf": 2},
            ("draw(4.0)", True), ("draw(4.5)", False), ("draw('paper')", True))

    def test_palette_constraints_together(self):
        schema = {
            "type": "object", "propertyNames": {"enum": ["ink", "dots"]},
            "required": ["ink", "dots"],
            "properties": {
                "ink": {"const": "red"},
                "dots": {"type": "array", "uniqueItems": True,
                         "items": {"type": "integer", "minimum": 2, "maximum": 8, "multipleOf": 2}},
            },
        }
        self.check_drawings(schema,
            ("draw({ink:'red',dots:[2,4,8]})", True),
            ("draw({ink:'red',dots:[2,4,2.0]})", False),
            ("draw({ink:'red',dots:[2,5]})", False),
            ("draw({ink:'red',dots:[2,10]})", False),
            ("draw({ink:'tan',dots:[2,4]})", False),
            ("draw({ink:'red',dots:[2,4],pad:1})", False))
