"""Exact report equality while private paths live for only one group of selections."""
from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector, Request, shape_flow, shape_source, return_text
from jstring.review_plan import review_rules, context_json
from jstring.review import review
from tests.test_review_contract import record

FILE = "Page.js"
SRC = 'function wash(m){ m.x = "blue"; } function drawPage(p){const m={}; if(p){wash(m);} draw(m);}'
FLOW = dict(helpers="direct",booleanInputs=[0])
BASE = dict(index=0,schema={"required":["x"]},flow=FLOW)
OTHER = dict(index=0,schema={"type":"object"},flow=FLOW)
PLAN = {"first":dict(match=True,fact="value_schema",contract=BASE,queue="value-schema"),
        "second":dict(match=True,fact="value_schema",contract=OTHER,queue="value-schema")}


def records(src=SRC):
    return [record(FILE,src,"draw(m)",label) for label in PLAN]


def req(src,opts,text="draw(m)"):
    a = src.index(text)
    return Request(FILE,a,a+len(text),"value_schema",opts)


class SamePoint(TestCase):
    def test_one_enumeration_for_distinct_schemas(self):
        view = Inspector({FILE:SRC})
        queries = [req(SRC,c) for c in (BASE,OTHER,dict(OTHER,index=2),dict(OTHER,index=False))]
        serial = [view.decide(q).to_dict() for q in queries]
        with patch.object(shape_flow,"explore",wraps=shape_flow.explore) as walk:
            replies = view.decide_many(queries)
            self.assertEqual(walk.call_count,2)  # second index has no argument
            self.assertEqual([r.to_dict() for r in replies],serial)
            replies[0].answer["facts"]["value_schema"]["helpers"][0]["target"]["line"] = 100
            self.assertEqual(replies[1].to_dict(),serial[1])
            view.decide_many(queries[:2])
            self.assertEqual(walk.call_count,3)

    def test_no_input_domain_or_layout_crossover(self):
        code = 'function page(p,q){const m=p?{x:"red"}:{}; draw(m);}'
        opts = [BASE,dict(BASE,flow=dict(FLOW,booleanInputs=[1])),dict(BASE,flow=dict(FLOW,booleanInputs=[0,1])),
                dict(index=0,schema=True),dict(index=0,schema=True,layout="go-composite")]
        view = Inspector({FILE:code})
        qs = [req(code,o) for o in opts]
        self.assertEqual([q.to_dict() for q in view.decide_many(qs)],[view.decide(q).to_dict() for q in qs])

    def test_independent_groups_revisions_and_mapped_positions(self):
        for old,paired in ((None,False),(SRC,True),(SRC.replace("blue",""),True),
                           (SRC.replace("blue",""),False)):
            prior = {FILE:old.encode()} if old else None
            left = records(old) if paired else None
            right = records()
            with patch.object(shape_flow,"explore",wraps=shape_flow.explore) as walk:
                results = review_rules(prior,{FILE:SRC.encode()},right,plan=PLAN,before_records=left)
                if old is None or old==SRC:
                    self.assertEqual(walk.call_count,1)
                elif paired:
                    self.assertEqual(walk.call_count,2)
            self.assertTrue(context_json(results))
            for i,group in enumerate(results["groups"]):
                key = group["rules"][0]
                expected = review(prior,{FILE:SRC.encode()},[right[i]],facts="value_schema",whole_match=True,
                                  before_records=[left[i]] if left else None,contract=PLAN[key]["contract"])
                self.assertEqual(group["report"],expected)

    def test_one_literal_projection_per_distinct_argument(self):
        text = 'draw({x:"blue"},[])'
        view = Inspector({FILE:text})
        queries = [req(text,dict(index=i,schema={"type":kind}),text)
                   for i in (0,1) for kind in ("object","array")]
        expected = [view.decide(q).to_dict() for q in queries]
        with patch.object(shape_source,"read",wraps=shape_source.read) as read:
            self.assertEqual([r.to_dict() for r in view.decide_many(queries)],expected)
            self.assertEqual(read.call_count,2)

    def test_disjoint_points_do_not_prefill(self):
        src = 'draw([1]); draw({});'
        rows = [record(FILE,src,call,name) for call,name in zip(("draw([1])","draw({})"),PLAN)]
        plan = deepcopy(PLAN)
        for entry in plan.values():
            del entry["contract"]["flow"]
        with patch.object(shape_source,"read",wraps=shape_source.read) as read:
            results = review_rules(None,{FILE:src.encode()},rows,plan=plan)
            self.assertEqual(read.call_count,2)
            self.assertEqual(len(results["groups"]),2)

    def test_json_and_plain_text_have_different_spelling_policies(self):
        src = 'function page(){ const x="{\\"a\\":0}"; draw(x); }'
        rows = [record(FILE,src,"x",name) for name in ("syntax","policy","plain")]
        plan = {name:dict(capture="X",fact="text_structure",contract=dict(model=m))
                for name,m in (("syntax","json-syntax"),("policy","json-first-last"))}
        plan["plain"] = dict(capture="X",fact="text_shape",contract=dict(region="any",symbol="a",minimum=1))
        with patch.object(return_text,"describe",wraps=return_text.describe) as solver:
            result = review_rules(None,{FILE:src.encode()},rows,plan=plan)
            self.assertEqual(solver.call_count,2)
        for row,group in zip(rows,result["groups"]):
            question = plan[row["ruleId"]]
            single = review(None,{FILE:src.encode()},[row],captures="X",facts=question["fact"],
                            contract=question["contract"])
            self.assertEqual(group["report"],single)
