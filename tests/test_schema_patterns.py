"""Draft 2020-12 pattern assertions on inert drawing captions and keys."""

from unittest import TestCase

from jstring.review_queue import select
from tests.test_value_schema import QUEUE, answer, page


class SchemaPatterns(TestCase):
    def check_drawings(self, schema, *examples):
        for src, valid in examples:
            with self.subTest(src=src, schema=schema):
                fact = answer(src, schema)
                self.assertTrue(fact["complete"], fact.get("reasons"))
                self.assertIs(fact["valid"], valid)
                self.assertEqual(bool(select(page(src, schema), QUEUE)[0]), not valid)

    def test_search_and_anchors(self):
        self.check_drawings({"pattern": "ink"},
                            ("draw('pink cloud')", True), ("draw('Ink')", False))
        self.check_drawings({"pattern": "^ink"},
                            ("draw('ink wash')", True), ("draw('pink')", False),
                            (r'draw("blue\nink")', False))
        self.check_drawings({"pattern": "ink$"},
                            ("draw('pink')", True), ("draw('ink wash')", False),
                            (r'draw("ink\n")', False))
        self.check_drawings({"pattern": "^ink$"},
                            ("draw('ink')", True), ("draw('pink')", False))

    def test_dot_reads_one_unicode_scalar_but_no_line_terminator(self):
        self.check_drawings({"pattern": "^a.b$"},
                            ("draw('a🖌b')", True), ("draw('a纸b')", True),
                            ("draw('a纸画b')", False), (r'draw("a\tb")', True),
                            (r'draw("a\rb")', False), (r'draw("a\nb")', False),
                            (r'draw("a\u2028b")', False), (r'draw("a\u2029b")', False))

    def test_alternatives_and_counted_classes(self):
        self.check_drawings({"pattern": "^red|blue$"},
                            ("draw('red dot')", True), ("draw('sky blue')", True),
                            ("draw('a red arc')", False))
        self.check_drawings({"pattern": "^(dot|arc)[A-Z]{2}[0-9]{1,2}$"},
                            ("draw('dotAB3')", True), ("draw('arcYZ42')", True),
                            ("draw('dotAB')", False), ("draw('arcYZ123')", False),
                            ("draw('dotAb2')", False), ("draw('arcYZ４')", False))

    def test_empty_match_and_nonstrings(self):
        self.check_drawings({"pattern": ""}, ("draw('')", True), ("draw('paper')", True))
        self.check_drawings({"pattern": "^$"}, ("draw('')", True), ("draw(' ')", False))
        self.check_drawings({"pattern": "^ink$"},
                            ("draw(2)", True), ("draw(false)", True), ("draw(null)", True),
                            ("draw(['wash'])", True), ("draw({shade:'red'})", True))

    def test_all_matching_key_patterns_and_literal_property_apply(self):
        schema = {
            "properties": {"inkRed": {"maxLength": 4}},
            "patternProperties": {
                "^ink": {"minLength": 3},
                "Red$": {"pattern": "^r"},
            },
            "additionalProperties": False,
        }
        self.check_drawings(schema,
                            ("draw({inkRed:'rose'})", True),
                            ("draw({inkRed:'rubyx'})", False),
                            ("draw({inkRed:'ra'})", False),
                            ("draw({inkRed:'blue'})", False),
                            ("draw({inkBlue:'sky',warmRed:'r'})", True),
                            ("draw({inkBlue:'sky',rim:'red'})", False))

    def test_search_in_keys_and_covered_extra_properties(self):
        schema = {
            "patternProperties": {"ink": {"type": "string"}},
            "additionalProperties": {"type": "integer"},
            "unevaluatedProperties": False,
        }
        self.check_drawings(schema,
                            ("draw({pinkDot:'rose',width:3})", True),
                            ("draw({pinkDot:3,width:3})", False),
                            ("draw({pinkDot:'rose',width:'thin'})", False))

    def test_pattern_coverage_crosses_all_of_but_additional_is_local(self):
        branch = {"allOf": [{"patternProperties": {"^tile": {"type": "integer"}}}]}
        self.check_drawings(dict(branch, unevaluatedProperties=False),
                            ("draw({tileA:1,tileB:2})", True),
                            ("draw({tileA:1,grid:2})", False))
        self.check_drawings(dict(branch, additionalProperties=False),
                            ("draw({tileA:1})", False))

    def test_property_names_checks_keys_without_covering_values(self):
        schema = {"propertyNames": {"pattern": "^pen[0-9]$"}}
        self.check_drawings(schema,
                            ("draw({pen1:'gold',pen2:false})", True),
                            ("draw({pen1:'gold',penBlue:'pen2'})", False),
                            ("draw({})", True))
        self.check_drawings(dict(schema, unevaluatedProperties=False),
                            ("draw({pen1:'gold'})", False))

    def test_unsupported_regular_expressions_remain_for_review(self):
        for schema in (
            {"pattern": r"^(ink)\1$"},
            {"pattern": "ink(?=ink)"},
            {"pattern": "(?<=ink)ink"},
            {"patternProperties": {"ink(?!Blue)": True}},
            {"propertyNames": {"pattern": "(?<!red)ink"}},
        ):
            src = "draw('inkink')" if "pattern" in schema else "draw({inkRed:'rose'})"
            with self.subTest(schema=schema):
                fact = answer(src, schema)
                self.assertFalse(fact["complete"])
                self.assertEqual(fact["comparison"], "unknown")
                self.assertTrue(select(page(src, schema), QUEUE)[0])
