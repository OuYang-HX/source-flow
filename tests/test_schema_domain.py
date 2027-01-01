"""Finite partitions and replay integrity, independently of public labels."""
from copy import deepcopy
from itertools import combinations
import json
from unittest import TestCase

from jstring.review_queue import select
from tests.test_value_schema import FACT, QUEUE, answer, page


class DomainTests(TestCase):
    def test_all_subsets_and_complements(self):
        colors = ["red","blue","pink"]
        for count in range(len(colors)+1):
            for group in combinations(colors,count):
                for color in colors:
                    schema = {"enum":list(group)}
                    src = "draw("+json.dumps(color)+")"
                    self.assertIs(answer(src,schema)["valid"],color in group)
                    self.assertIs(answer(src,{"not":schema})["valid"],color not in group)

    def test_coincident_cuts_and_overlapping_intervals(self):
        schema = {"oneOf":[{"minimum":-1,"maximum":2},{"exclusiveMinimum":0,"exclusiveMaximum":3}],
                  "not":{"multipleOf":3}}
        for i in range(-10,11):
            expected = ((-1<=i<=2)!=(0<i<3)) and i%3!=0
            self.assertIs(answer(f"draw({i})",schema)["valid"],expected)

    def test_no_raw_strings_numbers_or_annotation_payload(self):
        schema = {"const":{"hiddenField":"vividInk","size":934892},
                  "default":"hiddenText","format":"unregisteredFormat",
                  "contentSchema":{"$ref":"doNotRead"}}
        report = page("draw({size:934892, hiddenField:'vividInk'})",schema)
        self.assertFalse(select(report,QUEUE)[0])
        fact = report["items"][0]["after"]["facts"][FACT]
        self.assertEqual(fact["annotations"],["contentSchema","default","format"])
        for word in ("hiddenField","vividInk","934892","hiddenText","unregisteredFormat","doNotRead"):
            self.assertNotIn(word,json.dumps(report))

    def test_reject_invalid_or_unavailable_semantics(self):
        for schema in ({"multipleOf":0},{"multipleOf":-2},{"uniqueItems":1},{"format":False},
                       {"enum":False},{"const":7,"$schema":"unknown"},{"not":{"alien":1}}):
            self.assertEqual(answer("draw(7)",schema)["comparison"],"unknown")

    def test_damaged_tables_keep_the_call(self):
        report = page("draw([1, 'lime'])",{"enum":[[1,"lime"]],"items":{"multipleOf":1}})
        self.assertFalse(select(report,QUEUE)[0])
        for table in (None,{},{"constants":[],"numbers":[]},
                      {"constants":[["integer",0]],"numbers":[["integer",1,0]]},
                      {"constants":[["array",[]]],"numbers":[["integer",0,True]]}):
            item = deepcopy(report)
            item["items"][0]["after"]["facts"][FACT]["domain"] = table
            self.assertTrue(select(item,QUEUE)[0])
