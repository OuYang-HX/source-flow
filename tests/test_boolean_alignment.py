"""Changing a selected formula may leave summary counts exactly the same."""
from copy import deepcopy
import json
from unittest import TestCase
from unittest.mock import patch

from jstring.review import review
from jstring.review_context import context_json
from tests.test_review_contract import record

PARAMS = {"inputs": "parameters"}
COLUMNS = {"inputs": "columns", "nulls": "possible"}


def arguments(a, b, *, path="draw.js", frame="function plot(a,b,c){ return @; }", options=PARAMS,
              after_frame=None, raw=False):
    old, new = frame.replace("@", a), (after_frame or frame).replace("@", b)
    return dict(before={path: old.encode()}, after={path: new.encode()}, before_records=[record(path, old, a)],
                after_records=[record(path, new, b)], captures="X", facts="boolean_outcomes", contract=options,
                include_values=raw, pair_by_context=True)


def sql(a, b, **kw):
    return arguments(a, b, path="ink.sql", frame="SELECT shade FROM dots WHERE @;", options=COLUMNS, **kw)


def delta(**kw):
    return review(**kw, align_boolean_inputs=True)["items"][0]["booleanDelta"]


class BooleanAlignmentTests(TestCase):
    def test_marginals_miss_a_change_and_no_review_is_silenced(self):
        args = arguments("c !== (a && b)", "c !== (a || b)")
        first = review(**args)
        second = review(**args, align_boolean_inputs=True)
        self.assertEqual(first["summary"], second["summary"])
        self.assertNotIn("booleanAlignment", first)
        self.assertEqual(second["booleanAlignment"], "position")
        pair, = second["items"]
        self.assertTrue(pair["needsReview"])
        self.assertEqual(pair["booleanDelta"], dict(complete=True, reason="solved", side=None,
                         verdict="different", rows=8, same=4, different=4, whereChanged=4))
        self.assertNotIn("first", pair["booleanDelta"])
        pair.pop("booleanDelta")
        self.assertEqual(first["items"], [pair])
        args["include_values"] = True
        report = review(**args, align_boolean_inputs=True)
        self.assertEqual(report["items"][0]["booleanDelta"]["first"],
                         dict(inputs=[False, True, False], before=False, after=True))
        page = json.loads(context_json(report))["items"][0]["booleanDelta"]
        self.assertEqual(page, dict(verdict="different", rows=8, same=4, different=4, whereChanged=4))

    def test_column_identity_and_null_unknown_are_distinct(self):
        args = sql("ink AND NOT wet", "NOT wet AND INK")
        ans = delta(**args)
        self.assertEqual((ans["verdict"], ans["rows"], ans["different"]), ("equal", 9, 0))
        self.assertTrue(review(**args, align_boolean_inputs=True)["items"][0]["needsReview"])
        swap = delta(**sql("ink AND NOT wet", "wet AND NOT ink"))
        self.assertEqual((swap["verdict"], swap["whereChanged"]), ("different", 2))
        null = delta(**sql("ink", "ink IS TRUE", raw=True))
        self.assertEqual((null["different"], null["whereChanged"]), (1, 0))
        self.assertEqual(null["first"], dict(inputs=[None], before=None, after=False))
        self.assertEqual(delta(**sql("ink OR wet", "ink OR dry"))["verdict"], "unknown")
        different_table = sql("ink", "ink", after_frame="SELECT shade FROM tones WHERE @;")
        self.assertEqual(delta(**different_table)["verdict"], "unknown")

    def test_budget_and_unmapped_inputs(self):
        args = arguments("a || b", "a && b")
        with patch("jstring.review_boolean._MAX_ROWS", 8):
            failed = delta(**args)
            self.assertEqual((failed["reason"], failed["verdict"]), ("exhausted", "unknown"))
            self.assertEqual(failed["side"], "after")
        with patch("jstring.review_boolean._MAX_SQL_NODES", 1):
            self.assertEqual(delta(**sql("ink", "ink"))["reason"], "exhausted")
        self.assertEqual(delta(**arguments("a || b", "paint(a)"))["verdict"], "unknown")
        args["before_records"] = []
        self.assertEqual(delta(**args)["verdict"], "unknown")

    def test_against_unchanged_and_repeated_records(self):
        args = arguments("a && b", "a && b", raw=True)
        for key in ("before_records", "after_records"):
            args[key].append(dict(args[key][0], ruleId="label2"))
        report = review(**args, align_boolean_inputs=True, pending_only=True)
        self.assertEqual(report["summary"]["needsReview"], 2)
        a, b = report["items"]
        self.assertEqual(a["booleanDelta"]["verdict"], "equal")
        self.assertEqual(a["booleanDelta"], b["booleanDelta"])
        a["booleanDelta"]["same"] = 0
        self.assertEqual(b["booleanDelta"]["same"], 8)

    def test_bad_mode_and_private_output(self):
        args = arguments("a || b", "a && b")
        for kwargs in (dict(facts="value", contract=None), dict(before_records=None, pair_by_context=False),
                       dict(contract=None), dict(align_text_parameters=True)):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                review(**dict(args, **kwargs), align_boolean_inputs=True)
        with self.assertRaises(TypeError):
            review(**args, align_boolean_inputs=1)
        report = review(**args, align_boolean_inputs=True)
        altered = deepcopy(report)
        altered["items"][0]["booleanDelta"].update(rows=True, extra="hidden")
        page = context_json(altered)
        self.assertNotIn(b"hidden", page)
        self.assertEqual(json.loads(page)["items"][0]["booleanDelta"], dict(verdict="unknown"))
