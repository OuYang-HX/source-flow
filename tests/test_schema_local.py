"""Document-local schema references on literal drawing values."""

from unittest import TestCase

from jstring.review_queue import select
from tests.test_value_schema import QUEUE, answer, page


class LocalSchemaReferences(TestCase):
    def check(self, schema, *examples):
        for value, valid in examples:
            with self.subTest(value=value, schema=schema):
                src = f"draw({value})"
                fact = answer(src, schema)
                self.assertIs(fact["valid"], valid)
                self.assertEqual(fact["comparison"], "absent" if valid else "present")
                self.assertEqual(bool(select(page(src, schema), QUEUE)[0]), not valid)

    def unresolved(self, *schemas):
        src = 'draw("ink")'
        for schema in schemas:
            with self.subTest(schema=schema):
                self.assertEqual(answer(src, schema)["comparison"], "unknown")
                self.assertTrue(select(page(src, schema), QUEUE)[0])

    def test_named_definition_and_sibling_both_apply(self):
        schema = {"$defs": {"simple": {"type": "string", "minLength": 2}},
                  "$ref": "#/$defs/simple", "maxLength": 4}
        self.check(schema, ('"ink"', True), ('"a"', False), ('"chalk"', False), ("2", False))

    def test_pointer_tokens_decode_once(self):
        definitions = {"brush/wide": {"type": "string"}, "brush~wide": {"type": "boolean"},
                       "brush~1wide": {"type": "integer"}}
        for token, value in (("brush~1wide", '"reed"'), ("brush~0wide", "true"),
                             ("brush~01wide", "3")):
            self.check({"$defs": definitions, "$ref": "#/$defs/" + token},
                       (value, True), ("[]", False))

    def test_multilevel_definition_chain(self):
        schema = {
            "$defs": {
                "palette": {"$defs": {"paint": {"type": "string"}}},
                "wash": {"$ref": "#/$defs/palette/$defs/paint"},
                "shade": {"$ref": "#/$defs/wash"},
            },
            "$ref": "#/$defs/shade",
        }
        self.check(schema, ('"teal"', True), ("false", False))

    def test_nested_properties_reuse_one_target_on_distinct_values(self):
        shade = {"$ref": "#/$defs/shade"}
        schema = {"$defs": {"shade": {"type": "string"}},
                  "properties": {"panel": {"properties": {"rim": shade, "fill": dict(shade)}}}}
        self.check(schema, ('{"panel":{"rim":"red","fill":"blue"}}', True),
                   ('{"panel":{"rim":"red","fill":false}}', False),
                   ('{"panel":{"rim":false,"fill":"blue"}}', False))

    def test_boolean_targets(self):
        for flag in (True, False):
            self.check({"$defs": {"permit": flag}, "$ref": "#/$defs/permit"},
                       ('{"paper":"linen"}', flag))

    def test_nonlocal_and_unresolved_pointers_stay_queued(self):
        self.unresolved(*(
            {"$defs": {"brush": True}, "$ref": ref}
            for ref in ("palette.json#/$defs/brush", "urn:paint:palette#/$defs/brush",
                        "#/$defs/%62rush", "#/$defs/missing")
        ), {"const": True, "$ref": "#/const"})

    def test_resource_and_dynamic_keywords_stay_queued(self):
        local = {"$defs": {"ink": True}, "$ref": "#/$defs/ink"}
        self.unresolved({**local, "$id": "urn:paint:ink"}, {**local, "$anchor": "ink"},
                        {"$defs": {"ink": True}, "$dynamicRef": "#/$defs/ink"})

    def test_direct_and_indirect_reference_cycles_stay_queued(self):
        self.unresolved(
            {"$defs": {"ink": {"$ref": "#/$defs/ink"}}, "$ref": "#/$defs/ink"},
            {"$defs": {"ink": {"$ref": "#/$defs/wash"}, "wash": {"$ref": "#/$defs/ink"}},
             "$ref": "#/$defs/wash"},
        )
