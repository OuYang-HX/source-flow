"""One source-independent Boolean model across both verified selections."""
import json
from unittest import TestCase

from jstring.review import review
from jstring.review_context import context_json
from tests.test_review_contract import record


def compare(path, frame, a, b, contract, *, raw=False):
    before, after = frame.replace("@", a), frame.replace("@", b)
    return review({path: before.encode()}, {path: after.encode()}, [record(path, after, b)],
                  before_records=[record(path, before, a)], captures="X", facts="boolean_outcomes",
                  contract=contract, pair_by_context=True, explain_differences=True, include_values=raw)


class BooleanReview(TestCase):
    def test_context_keeps_counts_not_witnesses(self):
        args = "card.py", "def fill(a, b): return @\n", "a or not a", "a or b", {"inputs": "parameters"}
        report = compare(*args)
        item, = report["items"]
        self.assertTrue(item["needsReview"])
        self.assertEqual(item["difference"]["kind"], "result")
        old = item["before"]["facts"]["boolean_outcomes"]
        self.assertEqual(old["verdict"], "always-true")
        self.assertNotIn("witnesses", old)
        raw = compare(*args, raw=True)
        self.assertEqual(raw["items"][0]["after"]["facts"]["boolean_outcomes"]["witnesses"]["true"],
                         [False, True])
        page = context_json(raw)
        self.assertNotIn(b"witnesses", page)
        new = json.loads(page)["items"][0]["after"]["facts"]["boolean_outcomes"]
        self.assertEqual(new["inputOrder"], "parameters")
        self.assertTrue(new["conditional"])
        self.assertEqual(new["counts"], {"false": 1, "true": 3, "null": 0})
        self.assertEqual(new["essential"], [0, 1])

    def test_sql_null_is_not_always_false(self):
        query = "SELECT @ FROM sketches;"
        args = ("shade.sql", query, "ink AND NOT ink", "ink OR NOT ink")
        actual = compare(*args, {"inputs": "columns", "nulls": "possible"})
        item, = json.loads(context_json(actual))["items"]
        for side in ("before", "after"):
            fact = item[side]["facts"]["boolean_outcomes"]
            self.assertEqual(fact["verdict"], "mixed")
            self.assertEqual(fact["counts"]["null"], 1)
            self.assertEqual(fact["nulls"], "possible")
        two = compare(*args, {"inputs": "columns", "nulls": "absent"})
        item, = two["items"]
        self.assertEqual(item["before"]["facts"]["boolean_outcomes"]["verdict"], "always-false")
        self.assertEqual(item["after"]["facts"]["boolean_outcomes"]["verdict"], "always-true")
        self.assertTrue(item["needsReview"])

    def test_one_side_not_supported(self):
        report = compare("ink.js", "function paint(d) { return @; }",
                         "d || !d", "blend(d)", {"inputs": "parameters"})
        self.assertGreater(report["summary"]["needsReview"], 0)
        side, = [i["after"] for i in report["items"] if "after" in i]
        self.assertFalse(side["facts"]["boolean_outcomes"]["complete"])

    def test_parameters_cannot_be_assumed_from_missing_sql_policy(self):
        with self.assertRaises(ValueError):
            compare("a.sql", "SELECT @ FROM fills;", "tint", "ink", {"inputs": "columns"})
