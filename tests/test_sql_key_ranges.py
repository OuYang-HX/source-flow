"""Elementary range laws, independent of the teaching workbook."""
from dataclasses import replace
import itertools
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector, Reason, Request
from jstring.decision_errors import is_strict
from jstring.sql_key_ranges import KeyRange, describe

BASIC = dict(column="shade", minKey=-3, maxKey=4, rowsPerKey=10, maximumRows=30)


def question(predicate, options=None, *, start="-- 配色\nSELECT shade FROM palette ", tail=";"):
    src = f"{start}WHERE {predicate}{tail}".encode()
    offset = len(start.encode())
    q = Request("map.sql", offset, offset + len(f"WHERE {predicate}".encode()),
                "sql_predicate", BASIC if options is None else options)
    return Inspector({q.file: src}), q


def result(view, request):
    response = view.decide(request)
    if response.reason != Reason.SOLVED:
        raise AssertionError(response)
    return response.answer["facts"][request.fact]


def solve(predicate, **changes):
    return result(*question(predicate, dict(BASIC, **changes)))


def expand(ranges):
    return {v for a, b in ranges for v in range(a, b+1)}


class KeyRanges(TestCase):
    def test_cut_boundaries_and_merged_or(self):
        row = solve("shade = -1 OR shade BETWEEN 0 AND 1 OR shade = 1")
        self.assertEqual(row["ranges"], [[-1, 1]])
        self.assertEqual(row["falseRanges"], [[-3, -2], [2, 4]])
        self.assertEqual(row["unknownRanges"], [])
        self.assertEqual((row["rows"], row["comparison"]), (30, "within"))
        self.assertEqual(solve("0 <= SHADE", column="Shade")["comparison"], "over")
        self.assertEqual(solve("4 < shade")["ranges"], [])
        self.assertEqual(solve("shade <> -3")["ranges"], [[-2, 4]])
        self.assertEqual(solve("shade BETWEEN 4 AND 2")["rows"], 0)

    def test_null_not_in_and_comparison(self):
        row = solve("shade NOT IN (2, NULL, 3)")
        self.assertEqual(row["ranges"], [])
        self.assertEqual(row["falseRanges"], [[2, 3]])
        self.assertEqual(row["unknownRanges"], [[-3, 1], [4, 4]])
        self.assertEqual(solve("shade > NULL")["counts"], dict(true=0, false=0, unknown=80))
        self.assertEqual(solve("shade IS NULL")["ranges"], [])
        self.assertEqual(solve("shade IS NOT NULL")["ranges"], [[-3, 4]])
        self.assertEqual(solve("shade BETWEEN NULL AND 0")["unknownRanges"], [[-3, 0]])

    def test_three_valued_composition_by_explicit_enumeration(self):
        terms = ["shade > 1", "-2 > shade", "shade = NULL", "shade IN (2, NULL)"]
        for a, b, join in itertools.product(terms, terms, ("AND", "OR")):
            expr = f"NOT (({a}) {join} ({b}))"
            with self.subTest(expr=expr):
                view, q = question(expr)
                start = view.evaluator._data[q.file].index(b"shade", q.start)
                old = replace(q, contract={"columns": [dict(start=start, end=start+5,
                                                           values=list(range(-3, 5)))]})
                table, ranges = result(view, old), result(view, q)
                for label in ("true", "false", "unknown"):
                    field = "ranges" if label == "true" else label+"Ranges"
                    expected = {i-3 for i, bit in enumerate(table[label+"Bits"]) if bit == "1"}
                    self.assertEqual(expand(ranges[field]), expected)
                    self.assertEqual(ranges["counts"][label], 10 * len(expected))

    def test_wide_domain_does_not_expand(self):
        lo, hi = -(2**31), 2**31-1
        view, q = question("shade >= 0 AND shade < 2147483647", dict(BASIC, minKey=lo, maxKey=hi))
        with (patch.object(view, "_unit", side_effect=AssertionError("constructed a function")),
              patch.object(Inspector, "_ensure_flow", side_effect=AssertionError("requested control flow"))):
            part = result(view, q)
        self.assertEqual(part["partitions"], 4)
        self.assertEqual(part["ranges"], [[0, 2147483646]])
        self.assertEqual(part["rows"], 21474836470)
        self.assertEqual(sum(part["counts"].values()), 10 * (2**32))

    def test_reference_offsets_and_scope(self):
        view, q = question("p.shade >= -2 AND p.shade <= 2", start="-- 蓝\nSELECT * FROM palette AS p ")
        packet = result(view, q)
        data = view.evaluator._data[q.file]

        def original(position):
            span = position["byteOffset"]
            return data[span["start"]:span["end"]]
        self.assertEqual([original(x) for x in packet["references"]], [b"shade"] * 2)
        self.assertEqual([original(x) for x in packet["constants"]], [b"-2", b"2"])
        self.assertEqual(original(packet), b"WHERE p.shade >= -2 AND p.shade <= 2")
        self.assertTrue(packet["assumptions"])

    def test_non_equivalent_sources_and_detachment(self):
        view, q = question("shade = 1")
        first, second = view.decide_many([q, q])
        first.answer["facts"][q.fact]["ranges"].clear()
        self.assertEqual(second, view.decide(q))
        old_node = view.evaluator.exact_node(q.file, q.start, q.end)
        other, _ = question("shade = 2")
        model = KeyRange(q.file, old_node, "shade", -3, 4, 10, 30)
        packet = describe(other.evaluator, q.file, old_node, contract=model)
        self.assertFalse(packet["complete"])
        self.assertIsNone(packet["ranges"])
        self.assertIsNone(packet["rows"])

    def test_out_of_scope_expressions(self):
        for expr in ("other = 2", "a.shade = 2", "shade + 1 = 2", "0 > 1", "abs(shade) = 2",
                     "shade = 2.5", "shade = 2147483648", "shade = '3'", "shade = (SELECT 3)"):
            with self.subTest(expr=expr):
                view, q = question(expr)
                response = view.decide(q)
                self.assertEqual(response.reason, Reason.UNSUPPORTED)
                self.assertTrue(response.diagnostics)
        view, q = question("shade = 2", tail="; SELECT 2;")
        self.assertEqual(view.decide(q).reason, Reason.UNSUPPORTED)

    def test_bad_contract_or_budget(self):
        for changes in ({"minKey":5}, {"maxKey":2**31}, {"column":"p.shade"}, {"column":"where"},
                        {"column":"文"}, {"maximumRows":False}, {"rowsPerKey":2**53-1},
                        {"rowsPerKey":0}, {"extra":1}):
            view, q = question("shade = 2", dict(BASIC, **changes))
            self.assertEqual(view.decide(q).reason, Reason.INVALID_INPUT)
        for expr in ("shade IN ("+",".join(map(str, range(65)))+")", "shade" + " "*16384 + "> 1"):
            view, q = question(expr)
            self.assertEqual(view.decide(q).reason, Reason.EXHAUSTED)

    def test_internal_error_propagates(self):
        view, q = question("shade > 2")
        with patch("jstring.sql_key_ranges._partition", side_effect=ValueError("internal")):
            with self.assertRaisesRegex(ValueError, "internal"):
                view.decide(q)
        self.assertFalse(is_strict())
