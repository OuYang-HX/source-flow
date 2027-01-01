"""Schema composition on literal drawing instructions."""

import unittest

from jstring import Inspector, Request


class ValueSchemaComposition(unittest.TestCase):
    def check(self, schema, *examples):
        for literal, valid in examples:
            with self.subTest(schema=schema, literal=literal):
                src = f"draw({literal})"
                request = Request("a.js", 0, len(src.encode()), "value_schema",
                                  dict(index=0, schema=schema))
                fact = Inspector({"a.js": src}).decide(request).answer["facts"]["value_schema"]
                self.assertIs(fact["valid"], valid)
                self.assertEqual(fact["comparison"], "absent" if valid else "present")

    def test_all_of_with_nested_any_of(self):
        self.check({"allOf": [{"required": ["paper"]},
                              {"anyOf": [{"required": ["ink"]}, {"required": ["chalk"]}]}]},
                   ('{"paper":true,"ink":true,"chalk":true}', True),
                   ('{"paper":true,"chalk":true}', True),
                   ('{"paper":true}', False), ('{"ink":true}', False))

    def test_one_of_rejects_overlapping_matches(self):
        self.check({"oneOf": [{"required": ["arc"]}, {"required": ["line"]}]},
                   ('{"arc":true}', True), ('{"arc":true,"line":true}', False),
                   ('{"dot":true}', False))

    def test_not_inverts_the_whole_subschema(self):
        self.check({"not": {"type": "string", "minLength": 3}},
                   ('"ink"', False), ('"a"', True), ('["ink"]', True))

    def test_conditional_selects_one_branch(self):
        self.check({"if": {"required": ["brush"]}, "then": {"required": ["ink"]},
                    "else": {"required": ["chalk"]}},
                   ('{"brush":true,"ink":"red"}', True),
                   ('{"brush":true,"chalk":"blue"}', False),
                   ('{"chalk":"blue"}', True), ('{"ink":"red"}', False))
        self.check({"then": False, "else": False}, ('"canvas"', True))

    def test_contains_counts_only_matching_items(self):
        color = {"type": "string"}
        self.check({"contains": color}, ("[]", False), ('[true,"red"]', True))
        self.check({"contains": color, "minContains": 1, "maxContains": 2},
                   ("[true,false]", False), ('["red",false,"blue"]', True),
                   ('["red","blue","gold"]', False))
        self.check({"contains": color, "minContains": 0, "maxContains": 0},
                   ("[]", True), ("[false]", True), ('["red"]', False))

    def test_prefix_items_only_constrain_existing_slots(self):
        prefix = [{"type": "string"}, {"type": "boolean"}]
        self.check({"prefixItems": prefix, "items": {"type": "integer"}},
                   ('["ink"]', True), ('["ink",true,2,3]', True),
                   ('["ink",2]', False), ('["ink",true,2,"red"]', False))
        self.check({"prefixItems": prefix, "items": False},
                   ('["brush",true]', True), ('["brush",true,1]', False))

    def test_property_names_check_keys_instead_of_values(self):
        self.check({"propertyNames": {"minLength": 3, "maxLength": 5}},
                   ('{"ink":"a","paper":true}', True), ('{"x":"paper"}', False),
                   ('{"canvas":"ink"}', False), ("{}", True))

    def test_dependent_required_is_directional(self):
        self.check({"dependentRequired": {"dot": ["x", "y"]}},
                   ('{"x":1}', True), ('{"dot":false,"x":2}', False),
                   ('{"dot":false,"x":2,"y":1}', True))

    def test_dependent_schema_sees_the_whole_object(self):
        self.check({"dependentSchemas": {"brush": {"required": ["tone"],
                                                    "properties": {"tone": {"type": "string"}}}}},
                   ('{"tone":true}', True), ('{"brush":false}', False),
                   ('{"brush":true,"tone":false}', False),
                   ('{"brush":true,"tone":"blue"}', True))

    def test_additional_properties_are_local_to_the_schema(self):
        self.check({"properties": {"ink": True}, "additionalProperties": {"type": "boolean"}},
                   ('{"ink":"red","wet":true}', True), ('{"ink":"red","wet":"yes"}', False))
        self.check({"allOf": [{"properties": {"ink": True}}], "additionalProperties": False},
                   ("{}", True), ('{"ink":"red"}', False))

    def test_inapplicable_keywords_and_type_union(self):
        self.check({"type": ["string", "array"], "required": ["ink"],
                    "minLength": 3, "minItems": 1},
                   ('"red"', True), ('"a"', False), ('["a"]', True),
                   ("[]", False), ("true", False))
        self.check({"contains": False, "propertyNames": False, "minLength": 4},
                   ("true", True), ("2", True))

    def test_boolean_schemas(self):
        self.check(True, ('"chalk"', True), ('{"dot":false}', True))
        self.check(False, ('"chalk"', False), ('{"dot":false}', False))
