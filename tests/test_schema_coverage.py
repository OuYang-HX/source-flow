"""Draft 2020-12 evaluation annotations on inert drawing values."""

from unittest import TestCase

from jstring.review_queue import select
from tests.test_value_schema import QUEUE, answer, page


class SchemaCoverage(TestCase):
    def check_drawings(self, schema, *examples):
        for src, valid in examples:
            with self.subTest(src=src, schema=schema):
                self.assertIs(answer(src, schema)["valid"], valid)
                self.assertEqual(bool(select(page(src, schema), QUEUE)[0]), not valid)

    def test_any_of_collects_all_successful_properties(self):
        schema = {
            "anyOf": [
                {"properties": {"ink": {"type": "string"}}},
                {"properties": {"width": {"type": "integer"}}},
            ],
            "unevaluatedProperties": False,
        }
        self.check_drawings(schema,
            ("draw({ink:'gold',width:3})", True),
            ("draw({width:3,ink:'gold',rim:1})", False))

    def test_any_of_discards_failed_branch_properties(self):
        # The first arm can read rim successfully but lacks its required paper.
        schema = {
            "anyOf": [
                {"properties": {"rim": True}, "required": ["paper"]},
                {"properties": {"ink": True, "paper": True}},
            ],
            "unevaluatedProperties": False,
        }
        self.check_drawings(schema,
            ("draw({rim:2,ink:'red',paper:'linen'})", True),
            ("draw({rim:2,ink:'red'})", False),
            ("draw({ink:'red'})", True))

    def test_one_of_only_the_matching_style_contributes(self):
        schema = {
            "oneOf": [
                {"properties": {"style": {"const": "dot"}, "size": True}},
                {"properties": {"style": {"const": "line"}, "width": True}},
            ],
            "unevaluatedProperties": False,
        }
        self.check_drawings(schema,
            ("draw({style:'dot',size:2})", True),
            ("draw({style:'line',width:1})", True),
            ("draw({style:'line',size:2})", False),
            ("draw({})", False))

    def test_if_and_selected_branch(self):
        # The successful condition itself covers wet. On a dry sheet only
        # the else schema supplies coverage for the pencil.
        schema = {
            "if": {"required": ["wet"], "properties": {"wet": {"const": True}}},
            "then": {"properties": {"brush": True}},
            "else": {"properties": {"pencil": True}},
            "unevaluatedProperties": False,
        }
        self.check_drawings(schema,
            ("draw({wet:true,brush:'reed'})", True),
            ("draw({wet:true,pencil:'gold'})", False),
            ("draw({pencil:'blue'})", True),
            ("draw({brush:'reed'})", False))

    def test_dependent_schemas_apply_at_the_object_location(self):
        schema = {
            "properties": {"brush": True, "frame": True},
            "dependentSchemas": {
                "brush": {"properties": {"ink": True}},
                "frame": {"properties": {"rim": True}},
            },
            "unevaluatedProperties": False,
        }
        self.check_drawings(schema,
            ("draw({brush:'reed',ink:'gold',frame:true,rim:2})", True),
            ("draw({brush:'reed',ink:'gold'})", True),
            ("draw({brush:'reed',rim:2})", False))

    def test_explicit_additional_properties_consumes_extra_keys(self):
        schema = {"properties": {"ink": True}, "unevaluatedProperties": False}
        drawing = "draw({ink:'amber',tile:3})"
        self.check_drawings(schema, (drawing, False))
        self.check_drawings(dict(schema, additionalProperties=True), (drawing, True))
        self.check_drawings(dict(schema, additionalProperties={"type": "integer"}),
                            (drawing, True), ("draw({ink:'amber',tile:'sky'})", False))

    def test_nested_objects_have_separate_property_sets(self):
        schema = {
            "properties": {
                "left": {"properties": {"ink": True}, "unevaluatedProperties": False},
                "right": {"properties": {"rim": True}, "unevaluatedProperties": False},
            },
            "unevaluatedProperties": False,
        }
        self.check_drawings(schema,
            ("draw({left:{ink:'sky'},right:{rim:2}})", True),
            ("draw({left:{ink:'sky'},right:{ink:'sky'}})", False),
            ("draw({left:{ink:'sky'},ink:'sky'})", False))

    def test_unevaluated_properties_inside_all_of_is_local(self):
        ink = {"properties": {"ink": True}}
        pad = {"properties": {"pad": True}}
        src = "draw({ink:'rust',pad:2})"
        self.check_drawings({"allOf": [ink, pad], "unevaluatedProperties": False}, (src, True))
        self.check_drawings({"allOf": [dict(ink, unevaluatedProperties=False), pad]}, (src, False))

    def test_contains_marks_only_matching_positions(self):
        schema = {"contains": {"type": "integer"}, "unevaluatedItems": False}
        self.check_drawings(schema,
            ("draw([1,2,3])", True),
            ("draw([1,'ochre',3])", False),
            ("draw([])", False))

    def test_prefix_and_contains_cover_different_positions(self):
        schema = {
            "prefixItems": [{"const": "palette"}],
            "contains": {"type": "integer"},
            "unevaluatedItems": False,
        }
        self.check_drawings(schema,
            ("draw(['palette',2,4])", True),
            ("draw(['palette',2,'rim',4])", False),
            ("draw(['palette'])", False))

    def test_any_of_combines_noncontiguous_item_matches(self):
        schema = {
            "anyOf": [{"contains": {"const": "dot"}}, {"contains": {"const": "line"}}],
            "unevaluatedItems": False,
        }
        self.check_drawings(schema,
            ("draw(['line','dot','line'])", True),
            ("draw(['dot','arc','line'])", False))

    def test_failed_array_branch_cannot_cover_a_prefix(self):
        schema = {
            "anyOf": [
                {"prefixItems": [{"type": "string"}], "minItems": 3},
                {"contains": {"type": "integer"}},
            ],
            "unevaluatedItems": False,
        }
        self.check_drawings(schema,
            ("draw(['pen',1,2])", True),
            ("draw(['pen',1])", False),
            ("draw([1])", True))

    def test_only_remaining_items_must_match_the_tail_schema(self):
        schema = {"prefixItems": [{"type": "string"}], "unevaluatedItems": {"type": "integer"}}
        self.check_drawings(schema,
            ("draw(['ink'])", True),
            ("draw(['ink',1,2])", True),
            ("draw(['ink',1,'paper'])", False))
        self.check_drawings(dict(schema, items=True), ("draw(['ink',1,'paper'])", True))
