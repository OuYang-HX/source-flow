"""Dense domains are a source-only contract. Never create a database."""
from itertools import product
import json
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector, Reason, Request
from jstring.review import review
from jstring.review_context import context_json
from tests.test_review_contract import record
from tests.test_sql_ordered_prefix import DDL, INDEX, READ, FACT, request

OPTION = dict(access="ordered-range", minKey=0, maxKey=3, rowsPerTuple=2, maximumRows=32)


def decision(predicate, option=OPTION, index=INDEX):
    source = DDL + index + READ + predicate + ";"
    return Inspector({"p.sql": source}).decide(request(source, option=option))


class RangeWork(TestCase):
    def metric(self, predicate, option=OPTION):
        result = decision(predicate, option)
        self.assertEqual(result.reason, Reason.SOLVED, result.diagnostics)
        return result.answer["facts"][FACT]

    def test_residuals_are_not_counted_as_prefix_filters(self):
        fact = self.metric("shade >= 2 AND edge = 2")
        self.assertEqual((fact["tableRows"], fact["rows"], fact["visits"]), (128, 64, 64))
        fact = self.metric("shade = 2 AND edge <= 1 AND layer = 0")
        self.assertEqual((fact["rows"], fact["scanRanges"]), (16, [[64, 80]]))
        self.assertEqual(self.metric("shade >= 3 AND edge = 0")["rows"], 32)
        self.assertEqual(self.metric("shade = 3")["comparison"], "within-limit")
        self.assertEqual(self.metric("shade <= 1")["comparison"], "over-limit")

    def test_impossible_branches_overlap_and_zero(self):
        fact = self.metric("(shade = 1 AND edge > 1) OR shade <= 1 OR shade = 2 OR shade > 7")
        self.assertEqual((fact["rows"], fact["visits"], fact["scanRanges"]), (96, 112, [[0, 96]]))
        self.assertEqual(self.metric("shade > 8 AND layer = 2")["rows"], 0)
        self.assertEqual(self.metric("shade > 1 AND layer = 9")["visits"], 0)
        self.assertEqual(self.metric("shade = 2 OR shade = 2")["visits"], 64)

    def test_union_against_explicit_keys(self):
        for a, b in product(range(5), repeat=2):
            predicates = f"(shade = {a} AND edge < 2) OR ({b} < shade AND layer = 0)"
            rows = visits = 0
            for x, y, _ in product(range(4), repeat=3):
                hits = int(x == a and y < 2) + int(x > b)
                rows += 2 * bool(hits)
                visits += 2 * hits
            answer = self.metric(predicates)
            self.assertEqual((answer["rows"], answer["visits"]), (rows, visits))

    def test_shape_unknown_and_budget(self):
        for option in (dict(OPTION, rowsPerTuple=False), dict(OPTION, minKey=5),
                       dict(OPTION, minKey=None), dict(OPTION, maximumRows=-1), dict(OPTION, extra=1)):
            self.assertEqual(decision("shade = 1", option).reason, Reason.INVALID_INPUT)
        self.assertEqual(decision("shade = 1", dict(OPTION, maxKey=2**31-1)).reason, Reason.EXHAUSTED)
        for where, index in (("edge = 1", INDEX), ("shade = edge", INDEX), ("shade = 1", ""),
                             ("shade = 1", INDEX + "CREATE INDEX rim ON paper (layer); "),
                             ("shade = 1", INDEX.replace("CREATE", "CREATE UNIQUE"))):
            result = decision(where, index=index)
            self.assertEqual(result.reason, Reason.UNSUPPORTED)
            self.assertNotIn("rows", result.answer["facts"][FACT])
        with patch("jstring.sql_range_work.count", side_effect=RuntimeError("unexpected")):
            with self.assertRaisesRegex(RuntimeError, "unexpected"):
                decision("shade = 3")

    def test_context_and_key_models_stay_separate(self):
        source = DDL + INDEX + READ + "shade = 2;"
        data = {"p.sql": source.encode()}
        records = [record("p.sql", source, "paper")]
        report = review(data, data, records, before_records=records, captures="X", facts=FACT, contract=OPTION)
        result = json.loads(context_json(report))["items"][0]["after"]["facts"][FACT]
        self.assertEqual((result["rows"], result["visits"], result["comparison"]), (32, 32, "within-limit"))
        self.assertNotIn("scanRanges", result)
        self.assertEqual(Inspector(data).decide(request(source)).answer["facts"][FACT]["kind"],
                         "ordered-index-prefix")
