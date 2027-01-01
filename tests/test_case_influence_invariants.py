from itertools import product
from unittest import TestCase
from unittest.mock import patch

from jstring import sql_case_plan
from jstring.review import review
from jstring.review_queue import select
from tests.test_case_influence_public import _batch, _facts, _options, _FACT, _FILE
from tests.test_review_contract import record


class CaseInvariants(TestCase):
    def test_nested_rows_against_scalar_observations(self):
        expr = ("CASE WHEN red THEN CASE WHEN blue THEN '蓝' ELSE '灰' END "
                "WHEN green IS NULL THEN '墨蓝' WHEN red IS NULL THEN '蓝' ELSE '蓝' END")
        box = list(product((False,True,None), repeat=3))

        def color(red, blue, green):
            if red:
                return "蓝" if blue else "灰"
            return "墨蓝" if green is None else "蓝"

        projections = {"sql-text": str, "sql-length": len, "sql-structure": lambda s: "蓝" in s}
        cases = list(product(projections, range(1,8)))
        options = [_options(name, mask, "possible") for name,mask in cases]
        with patch.object(sql_case_plan,"extract",wraps=sql_case_plan.extract) as extract:
            data = _facts(expr,*options)
            self.assertEqual(extract.call_count,1)
        for (name,mask),f in zip(cases,data):
            values = [projections[name](color(*row)) for row in box]
            def allowed(a,b):
                return all(a[i]==b[i] or mask & (1<<i) for i in range(3))
            expected = any(allowed(a,b) and x!=y for a,x in zip(box,values) for b,y in zip(box,values))
            self.assertEqual(f["comparison"], "changes" if expected else "stable")
            if expected:
                a,b = f["changeWitness"]
                self.assertTrue(allowed(box[a],box[b]))
                self.assertNotEqual(values[a],values[b])
            self.assertNotIn("墨蓝", repr(f))

    def test_nullability_and_work_bound(self):
        expr = "CASE WHEN " + " OR ".join(f"c{i}" for i in range(11)) + " THEN '蓝' ELSE '灰' END"
        yes, no, outside = _batch(expr, _options("sql-text",1024), _options("sql-text",1,"possible"),
                                  _options("sql-text",2048))
        self.assertEqual([r.reason.value for r in (yes,no,outside)],["solved","exhausted","unsupported"])
        self.assertEqual(yes.answer["facts"][_FACT]["rows"], 2048)

    def test_review_freezes_table_and_checks_evidence(self):
        expr = "CASE WHEN ink THEN '蓝蓝' ELSE '灰' END"
        source = f"SELECT {expr} FROM panel;"
        opts = _options("sql-structure",1,"possible")
        def iterator():
            opts["transitions"][1][0]=1
            yield record(_FILE,source,expr)
        report = review(None,{_FILE:source.encode()},iterator(),captures="X",facts=_FACT,contract=opts)
        fact = report["items"][0]["after"]["facts"][_FACT]
        self.assertEqual(fact["comparison"],"stable")
        self.assertFalse(select(report,"input-influence")[0])
        fact["nulls"] = "absent"
        self.assertTrue(select(report,"input-influence")[0])
        fact["nulls"] = "possible"
        fact["evidence"][-1]["role"] = []
        self.assertTrue(select(report,"input-influence")[0])
