"""Explicit Draft 2020-12 documents for classroom drawing captions."""
import json
from unittest import TestCase

from jstring.review_context import context_json
from jstring.review_queue import select
from tests.test_value_schema import QUEUE, answer, page


DRAFT = "https://json-schema.org/draft/2020-12/schema"
ROOT = "https://example.org/cards/root.json"


class SchemaDocuments(TestCase):
    def check(self, schema, *examples):
        for value, valid in examples:
            with self.subTest(value=value, schema=schema):
                src = f"draw({value})"
                fact = answer(src, schema)
                self.assertIs(fact["valid"], valid)
                self.assertEqual(fact["comparison"], "absent" if valid else "present")
                self.assertEqual(bool(select(page(src, schema), QUEUE)[0]), not valid)

    def unresolved(self, *schemas):
        src = "draw('ink')"
        for schema in schemas:
            with self.subTest(schema=schema):
                self.assertEqual(answer(src, schema)["comparison"], "unknown")
                self.assertTrue(select(page(src, schema), QUEUE)[0])

    def test_anchors_in_definitions_and_properties(self):
        schema = {"$schema": DRAFT, "$defs": {"ink": {"$anchor": "shade", "type": "string"}},
                  "properties": {"rim": {"$ref": "#shade", "$anchor": "edge", "minLength": 2},
                                 "fill": {"$ref": "#edge"}}}
        self.check(schema, ("{rim:'sky',fill:'rose'}", True), ("{fill:'a'}", False),
                   ("{rim:12}", False), ("{fill:12}", False))

    def test_dialect_gate_and_bad_anchors(self):
        plain = {"$defs": {"ink": {"$anchor": "tone", "type": "string"}}, "$ref": "#tone"}
        self.unresolved(plain, {"$schema": DRAFT, "$ref": "#missing"},
                        {"$schema": DRAFT, "$defs": {"a": {"$anchor": "tone"},
                         "b": {"$anchor": "tone"}}, "$ref": "#tone"},
                        {"$schema": DRAFT, "$defs": {"a": {"$anchor": "2tone"}}, "$ref": "#2tone"})

    def test_fragment_decodes_utf8_once_before_pointer_tokens(self):
        defs = {"蓝 纸": {"type": "string"}, "red/ink~": {"type": "boolean"},
                "red%20ink": {"type": "integer"}, "red ink": False}
        for token, value in (("%E8%93%9D%20%E7%BA%B8", "'blue'"),
                             ("red%7E1ink%7E0", "true"), ("red%2520ink", "7")):
            self.check({"$schema": DRAFT, "$defs": defs, "$ref": "#/$defs/" + token},
                       (value, True), ("[]", False))

    def test_malformed_fragments_do_not_fall_back_to_literal_keys(self):
        for key in ("ink%", "ink%2", "ink%GG", "ink%FF", "ink%C0%AF", "ink%7E2"):
            self.unresolved({"$schema": DRAFT, "$defs": {key: True, "ink�": True},
                             "$ref": "#/$defs/" + key})

    def test_nested_resource_resolves_local_pointer_and_anchor(self):
        leaf = {"$id": "leaf.json", "$defs": {"tone": {"$anchor": "shade", "type": "integer"}},
                "properties": {"fill": {"$ref": "#shade"}, "rim": {"$ref": "#/$defs/tone"}}}
        schema = {"$schema": DRAFT, "$id": ROOT,
                  "$defs": {"tone": {"$anchor": "shade", "type": "string"}, "paper": leaf},
                  "properties": {"ink": {"$ref": "#shade"}, "panel": {"$ref": "leaf.json"},
                                 "size": {"$ref": "leaf.json#shade"}}}
        self.check(schema, ("{ink:'red',panel:{rim:2,fill:3},size:4}", True),
                   ("{ink:1}", False), ("{panel:{rim:'tan'}}", False),
                   ("{panel:{fill:'tan'}}", False), ("{size:'red'}", False))
        self.unresolved({"$schema": DRAFT, "$id": ROOT, "$ref": "missing.json#shade"})

    def test_descent_required_on_every_reference_cycle(self):
        schema = {"$schema": DRAFT, "type": "object", "required": ["ink"],
                  "properties": {"ink": {"type": "string"}, "layer": {"$ref": "#"}}}
        self.check(schema, ("{ink:'red',layer:{ink:'blue'}}", True), ("{ink:'red',layer:{}}", False))
        self.check({"$schema": DRAFT, "type": "array", "items": {"$ref": "#"}},
                   ("[[],[[]]]", True), ("[[1]]", False))
        self.unresolved({"$schema": DRAFT, "$ref": "#"},
                        {"$schema": DRAFT, "anyOf": [{"type": "string"}, {"$ref": "#"}]},
                        {"$schema": DRAFT, "items": {"$ref": "#"}, "anyOf": [{"$ref": "#"}, True]})

    def test_dynamic_anchor_within_one_resource(self):
        schema = {"$schema": DRAFT, "$dynamicAnchor": "sheet", "type": "object",
                  "properties": {"frame": {"$dynamicRef": "#sheet"}}}
        self.check(schema, ("{frame:{frame:{}}}", True), ("{frame:{frame:2}}", False))

    def test_anonymous_review_evidence(self):
        schema = {"$schema": DRAFT, "$id": ROOT,
                  "$defs": {"paintLayer": {"$anchor": "brushTone", "type": "string"}},
                  "properties": {"canvasEdge": {"$ref": "#brushTone"}}}
        for src in ("draw({canvasEdge:'orchidWash'})", "draw({canvasEdge:2})"):
            report = page(src, schema)
            text = json.dumps(report) + context_json(report, queue=QUEUE).decode()
            for token in (ROOT, "paintLayer", "brushTone", "canvasEdge", "orchidWash"):
                self.assertNotIn(token, text)

    def test_outer_dynamic_scope_does_not_leak_to_sibling(self):
        # A set of nested frames. The plain version accepts unlabeled children.
        base = {"$id":"frame.json","$dynamicAnchor":"node","type":"object",
                "properties":{"child":{"$dynamicRef":"#node"}}}
        titled = {"$id":"cover.json","$dynamicAnchor":"node","$ref":"frame.json","required":["title"]}
        schema = {"$schema":DRAFT,"$id":ROOT,"$defs":{"base":base,"cover":titled},
                  "properties":{"first":{"$ref":"cover.json"},"last":{"$ref":"frame.json"}}}
        self.check(schema, ("{first:{title:1,child:{title:2}},last:{child:{}}}",True),
                   ("{first:{title:1,child:{}}}",False),("{last:{child:{},title:1}}",True))
        base["properties"]["child"] = {"$ref":"#node"}
        self.check(schema, ("{first:{title:1,child:{}}}",True))

    def test_relative_resource_uniqueness_and_hidden_data(self):
        schema = {"$schema":DRAFT,"$id":ROOT,"$defs":{"layer":{"$id":"group/wash",
                  "$ref":"../level"},"shade":{"$id":"level","type":"integer"}},"$ref":"group/wash"}
        self.check(schema, ("4",True),("'ink'",False))
        self.unresolved({**schema,"allOf":[{"$id":"./level"}]},
                        {"$schema":DRAFT,"$ref":"#/default","default":{"type":"string"}},
                        {"$schema":DRAFT,"$ref":"#ghost","const":{"$anchor":"ghost"}},
                        {"$schema":DRAFT,"$ref":"file:///palette.json"},
                        {"$schema":DRAFT,"$id":ROOT,"$ref":"https://example.org/other.json"})

    def test_branch_annotations_and_recursion(self):
        schema = {"$schema":DRAFT, "type":"object","$defs":{"b":{"properties":{
            "page":{"$ref":"#"},"line":{"type":"string"}}}},
            "allOf":[{"$ref":"#/$defs/b"}],"unevaluatedProperties":False}
        self.check(schema, ("{page:{line:'ink'}}",True), ("{page:{extra:1}}",False),
                   ("{line:'red',page:{page:{line:0}}}",False))
