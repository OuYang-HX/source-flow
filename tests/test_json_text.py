"""Wire syntax, decoded names, interpretation conflicts and correlated CASE arms."""
from unittest import TestCase

from jstring import Inspector, Request, json_text as grammar, text_spelling
from jstring.decision_errors import Exhausted, Unsupported


def observe(model,doc,**options):
    return grammar.test(doc,dict(model=model,**options))


class JsonText(TestCase):
    def test_grammar_and_malformed_value(self):
        for text in ("Infinity","NaN","-Infinity","[] {}","01","[1,]","["," ","{a:null}",'"a\tb"'):
            self.assertTrue(observe("json-syntax",text))
            with self.assertRaises(Unsupported):
                observe("json-duplicates",text)
        for text in ("-1.2E-34","true","null",r'"a\tb"','{"ink": 1, "ink": 2}'):
            self.assertFalse(observe("json-syntax",text))
        self.assertTrue(grammar.syntax_bytes(b"\xff"))

    def test_unescape_before_counting_same_scope(self):
        self.assertTrue(observe("json-duplicates",r'{"tone":0,"\u0074one":0}'))
        self.assertFalse(observe("json-duplicates",'[{"x":0},{"x":1}]'))
        self.assertTrue(observe("json-duplicates",'{"a":0,"a":{"x":0,"x":1},"a":0}'))

    def test_policies_compare_complete_typed_trees(self):
        for text in ('{"x":1,"x":true}','[{"x":[1,2],"x":[2,1]}]'):
            self.assertTrue(observe("json-first-last",text))
        for text in ('{"x":1,"x":2,"x":1.0}','{"x":{"a":1,"b":false},"x":{"b":false,"a":1e0}}',
                     '{"a":0,"a":{"x":0,"x":1},"a":0}'):
            self.assertFalse(observe("json-first-last",text))

    def test_only_declared_identifier_is_case_insensitive(self):
        opts = dict(field="tone",reserved="indigo")
        self.assertTrue(observe("json-reserved",'{"tone":"InDiGo"}',**opts))
        self.assertFalse(observe("json-reserved",'{"tone":"indigo "}',**opts))
        for text in ('{"tone":"indigo","tone":"other"}','{"Tone":"indigo"}','{"tone":true}'):
            with self.assertRaises(Unsupported):
                observe("json-reserved",text,**opts)

    def test_budget_counts_structural_brackets_only(self):
        self.assertFalse(observe("json-syntax",'"'+"["*120+'"'))
        with self.assertRaises(Exhausted):
            observe("json-syntax","["*70+"]"*70)
        with self.assertRaises(Exhausted):
            grammar.syntax_bytes(b" "*65537)

    def test_literal_boundaries_do_not_create_a_second_decode(self):
        self.assertEqual(text_spelling.decode(r'"\\n"',"java"),r"\n")
        self.assertEqual(text_spelling.decode(r'"\n"',"go"),"\n")
        for raw in (r'"\x42"',r'"\uD800"','"a" "b"'):
            with self.assertRaises(Unsupported):
                text_spelling.decode(raw,"python")

    def test_same_boolean_controls_both_case_arms(self):
        expr = "CASE WHEN warm THEN '{}' ELSE CASE WHEN warm THEN '!' ELSE '[]' END END"
        src = "SELECT "+expr+" FROM panel;"
        req = Request("A.sql",7,7+len(expr),"text_structure",
                      dict(model="json-syntax",dialect="postgresql",nulls="excluded"))
        f = Inspector({"A.sql":src}).decide(req).answer["facts"]["text_structure"]
        self.assertEqual(f["comparison"],"absent")
        self.assertEqual(f["other"],[0,1])
