"""Compare drawing conditions without loading them as code."""
import json
import unittest
from dataclasses import replace
from unittest.mock import patch

from jstring import Inspector, Request
from jstring.boolean_pair import compare

PARAMS = {"inputs": "parameters"}


def named(*names, nullable=False):
    return {"inputs": [{"name": n, "nullable": nullable} for n in names]}


def draw(expr, params="a,b", *, select=None):
    if params is None:
        file, source = "dots.sql", "SELECT shade FROM dots WHERE " + expr
    else:
        file, source = "dots.js", f"function draw({params}) {{ return {expr}; }}"
    part = select or expr
    start = source.encode().rindex(part.encode())
    return Inspector({file: source}), Request(file, start, start + len(part.encode()), "boolean_outcomes")


class BooleanPair(unittest.TestCase):
    def unknown(self, left, right, reason, side, contract=PARAMS):
        answer = compare(left, right, contract=contract)
        self.assertEqual(answer, dict(complete=False, verdict="unknown", reason=reason, side=side,
                                     rows=None, same=None, different=None, whereChanged=None, first=None))

    def test_matching_summaries(self):
        left = draw("c !== (a && b)", "a,b,c")
        right = draw("c !== (a || b)", "a,b,c")
        summaries = []
        for view, req in (left, right):
            part = view.decide(replace(req, contract=PARAMS)).answer["facts"][req.fact]
            summaries.append([part[k] for k in ("counts", "witnesses", "essential")])
        self.assertEqual(*summaries)
        self.assertEqual(compare(left, right, contract=PARAMS), dict(
            complete=True, reason="solved", side=None, verdict="different",
            rows=8, same=4, different=4, whereChanged=4,
            first=dict(inputs=[False, True, False], before=False, after=True)))

    def test_alignment(self):
        left = draw("amber", "amber,ink")
        right = draw("amber", "ink,amber")
        view, req = draw("x", "x,y")
        self.assertEqual(compare(left, (view, replace(req, contract=PARAMS)),
                                 contract=PARAMS)["verdict"], "equal")
        changed = compare(left, right, contract=PARAMS)
        self.assertEqual(changed["different"], 2)
        self.assertNotIn("amber", json.dumps(changed))
        equal = compare(left, right, contract=named("ink", "amber"))
        self.assertEqual(equal["verdict"], "equal")
        self.assertIsNone(equal["first"])
        self.unknown(left, right, "unsupported", "before", named("amber", "blue"))
        self.unknown(left, draw("a", "a"), "unsupported", "pair")

    def test_sql_order_and_unknown(self):
        schema = named("a", "b", nullable=True)
        left = draw("a AND NOT b", None)
        same = draw("NOT b AND a", None)
        other = draw("b AND NOT a", None)
        self.assertEqual(compare(left, same, contract=schema)["same"], 9)
        self.assertEqual(compare(left, other, contract=schema)["whereChanged"], 2)
        self.unknown(left, other, "invalid_input", "contract", {"inputs": "columns", "nulls": "possible"})
        self.unknown(left, other, "unsupported", "before")
        answer = compare(draw("a", None), draw("a IS TRUE", None), contract=named("a", nullable=True))
        self.assertEqual((answer["rows"], answer["different"], answer["whereChanged"]), (3, 1, 0))
        self.assertEqual(answer["first"], dict(inputs=[None], before=None, after=False))

    def test_limits(self):
        names = [f"p{i}" for i in range(16)]
        params = ",".join(names)
        result = compare(draw(" && ".join(names), params), draw("p0 && !p0", params), contract=PARAMS)
        self.assertEqual((result["rows"], result["same"]), (65536, 65535))
        self.assertEqual(result["first"], dict(inputs=[True] * 16, before=True, after=False))
        sql = draw(" OR ".join(names), None)
        self.unknown(sql, sql, "exhausted", "pair", named(*names, nullable=True))

    def test_invalid_selection_or_contract(self):
        good = draw("a && b")
        partial = draw("a && b", select="a")
        view, req = good
        self.unknown(partial, good, "unsupported", "before")
        self.unknown(good, partial, "unsupported", "after")
        self.unknown(good, (view, replace(req, start=-1)), "invalid_input", "after")
        self.unknown((view, replace(req, fact="value")), good, "invalid_input", "before")
        self.unknown(good, (view, replace(req, contract=named("a", "b"))), "invalid_input", "after")
        self.unknown(good, good, "invalid_input", "contract", named("a", "a"))
        with patch("jstring.boolean_expression.extract", side_effect=ValueError("bug")):
            with self.assertRaisesRegex(ValueError, "bug"):
                compare(good, good, contract=PARAMS)
