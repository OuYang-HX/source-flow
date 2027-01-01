"""Rule-based PR batches reuse syntax and preserve single-rule outcomes."""
from copy import deepcopy
import json
from unittest import TestCase
from unittest.mock import patch

from evaluation.quality import mixed_review_cases as cases, mixed_review_study as study
from jstring import review_plan as batch
from jstring.review import review
from jstring.review_cli import _encode_report
from tests.test_review_contract import record

FILE = "Drawing.py"
CALL = "draw(x)"
RAW = "def draw(x: bool):\n    if x: draw(False)\ndef paint(x: bool):\n    draw(x)\n"
FILES = {FILE:RAW.encode()}
PLAN = {"first":dict(fact="call_progress",match=True,contract=dict(model="boolean"),queue="call-progress"),
        "copy":dict(fact="call_progress",match=True,contract=dict(model="boolean"),queue="call-progress"),
        "syntax":dict(fact="syntax",capture="X")}
ROWS = [record(FILE,RAW,CALL,name) for name in PLAN]


def run(rows=ROWS,plan=PLAN,**options):
    return batch.review_rules(None,FILES,rows,plan=plan,**options)


class GroupReviews(TestCase):
    def test_equivalence_and_record_accounting(self):
        for name,case in cases.cases().items():
            with self.subTest(name=name):
                baseline = study.independent(case)
                grouped = study.together(case)
                self.assertEqual(study.signature(grouped,case),study.signature(baseline,case))
                self.assertEqual(len(grouped["groups"]),1 if name=="shared" else 4)
                self.assertEqual(grouped["records"],len(case[2])+len(case[3]))

    def test_duplicate_ranges_solve_once_and_publish_independent_proofs(self):
        from jstring.call_progress import describe
        stats = {}
        with patch("jstring.call_progress.describe",wraps=describe) as decide:
            data = run(stats=stats)
        self.assertEqual(decide.call_count,1)
        self.assertEqual((stats["records"],stats["rules"],stats["groups"]),(3,3,2))
        first,second = data["groups"][0]["report"]["items"]
        self.assertEqual([first["ruleId"],second["ruleId"]],["first","copy"])
        first["after"]["facts"]["call_progress"]["returns"].clear()
        self.assertEqual(second["after"]["facts"]["call_progress"]["returns"],[0,1])

    def test_mixed_observations_and_different_options(self):
        a = dict(PLAN["first"])
        other = {"paper":a,"transfer":dict(fact="argument_transfer",match=True,
                        contract=dict(entry="paint",inputMask=1,outputMask=1,
                                      where=[dict(argument=0,op="eq",value="red")]))}
        rows = [record(FILE,RAW,CALL,k) for k in other]
        results = run(rows,other)
        for group in results["groups"]:
            name, = group["rules"]
            rule = other[name]
            expected = review(None,FILES,[r for r in rows if r["ruleId"]==name],whole_match=True,
                              facts=rule["fact"],contract=rule["contract"])
            self.assertEqual(group["report"],expected)

    def test_each_group_selects_its_own_queue(self):
        data = run()
        result = json.loads(batch.context_json(data))
        self.assertEqual(result["groupCount"],2)
        first,second = result["groups"]
        self.assertEqual(first["context"]["queue"]["deferred"],2)
        self.assertEqual(len(second["context"]["items"]),1)
        pages = list(batch.context_pages(data,max_bytes=2048))
        self.assertTrue(all(len(p)<=2048 and p.endswith(b"\n") for p in pages))
        self.assertEqual([json.loads(p)["group"]["index"] for p in pages],[0,1])
        self.assertEqual([json.loads(p)["context"] for p in pages],[first["context"],second["context"]])
        with self.assertRaises(ValueError):
            batch.context_json(data,max_bytes=120)
        raw = _encode_report(data,None)
        self.assertEqual(json.loads(raw),data)
        with self.assertRaises(ValueError):
            _encode_report(data,len(raw)-1)

    def test_shared_limits_missing_rows_and_unknown_rules_fail_closed(self):
        with self.assertRaisesRegex(ValueError,"before record 3"):
            batch.review_rules(FILES,FILES,ROWS,plan=PLAN,before_records=ROWS,max_records=5)
        for bad in (dict(ROWS[0],text="stale"),dict(ROWS[0],ruleId="other"),
                    dict(ROWS[0],ruleId=None),dict(ROWS[0],file="missing.py")):
            with self.assertRaisesRegex(ValueError,"after record 2"):
                run([ROWS[0],bad])
        for key in ("match","fact","contract","queue"):
            change = {"match":False,"fact":"missing","contract":{},"queue":"argument-language"}[key]
            with self.assertRaises(ValueError):
                run([],dict(PLAN,first=dict(PLAN["first"],**{key:change})))
        for raw in (b'{"A":{},"A":{}}',b'{"x":{"fact":"syntax","fact":"control"}}',b"\xff"):
            with self.assertRaises(ValueError):
                batch.parse(raw)

    def test_before_only_unused_and_empty_inputs(self):
        result = batch.review_rules(FILES,FILES,[],plan=PLAN,before_records=[ROWS[0]],incremental_syntax=True)
        self.assertEqual(result["summary"]["byStatus"],{"removed":1})
        self.assertEqual(result["unusedRules"],["copy","syntax"])
        self.assertEqual(result["groups"][0]["rules"],["first"])
        unused = run([])
        self.assertEqual(json.loads(batch.context_json(unused))["groups"],[])
        self.assertEqual(len(list(batch.context_pages(unused))),1)

    def test_records_and_plan_are_bound_before_later_generator_edits(self):
        plan = deepcopy(PLAN)
        row = deepcopy(ROWS[0])
        def mutable():
            plan["first"]["contract"].clear()
            yield row
            row.update(text="changed")
            yield ROWS[1]
        result = run(mutable(),plan)
        self.assertEqual(result["records"],2)
        self.assertEqual(json.loads(batch.context_json(result))["groups"][0]["context"]["queue"]["deferred"],2)
