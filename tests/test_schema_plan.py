"""Template reuse is local to one decision batch or one queue pass."""
from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector, Request, shape_schema
from jstring.review import review
from jstring.review_queue import select
from tests.test_review_contract import record

FACT,QUEUE,FILE = "value_schema","value-schema","Card.js"
SCHEMA = {"$schema":shape_schema.DIALECT,"$dynamicAnchor":"paint","properties":{
    "tone":{"pattern":"^[a-z]+$"},"next":{"$dynamicRef":"#paint"},"n":{"multipleOf":3}}}
CALLS = ("draw({tone:'lake',n:6})","draw({next:{tone:'red'},n:9})","draw({tone:'Y',n:5})")
SOURCE = ";".join(CALLS)+";"
OPTIONS = dict(index=0,schema=SCHEMA)


def query(call,contract):
    start = SOURCE.index(call)
    return Request(FILE,start,start+len(call),FACT,contract)


class SchemaPlan(TestCase):
    def test_compile_once_fresh_state_per_value(self):
        view = Inspector({FILE:SOURCE})
        jobs = [query(c,deepcopy(OPTIONS)) for c in CALLS]
        single = [view.decide(r).to_dict() for r in jobs]
        with patch.object(shape_schema,"compile_schema",wraps=shape_schema.compile_schema) as build:
            answers = view.decide_many(jobs)
            self.assertEqual(build.call_count,1)
            self.assertEqual(single,[r.to_dict() for r in answers])
            view.decide_many(jobs)
            self.assertEqual(build.call_count,2)
        answers[0].answer["facts"][FACT]["schema"].clear()
        answers[0].answer["facts"][FACT]["domain"]["matches"].clear()
        self.assertEqual(answers[1].to_dict(),single[1])

    def test_first_failure_cannot_poison_or_be_masked(self):
        view = Inspector({FILE:SOURCE})
        jobs = [query(CALLS[0],dict(index=0,schema=s))
                for s in ({"const":True},{"const":1},{"$ref":"elsewhere"},SCHEMA,
                          {"minLength":True},SCHEMA,{"minLength":1},SCHEMA)]
        self.assertEqual([view.decide(r).to_dict() for r in jobs],
                         [r.to_dict() for r in view.decide_many(jobs)])

    def test_queue_rechecks_typed_evidence(self):
        report = review(None,{FILE:SOURCE.encode()},[record(FILE,SOURCE,c) for c in CALLS],
                        whole_match=True,facts=FACT,contract=OPTIONS)
        with patch.object(shape_schema,"compile_schema",wraps=shape_schema.compile_schema) as build:
            self.assertEqual(len(select(report,QUEUE)[0]),1)
            self.assertEqual(build.call_count,1)
            report["items"][1]["after"]["facts"][FACT]["schema"]["$schema"] = 1
            self.assertEqual(len(select(report,QUEUE)[0]),2)
            self.assertEqual(build.call_count,3)

    def test_different_definitions_with_data_dependent_fields(self):
        text = "draw({x:'red'});draw({wide:'darkgreen'});"
        view = Inspector({FILE:text})
        jobs = [Request(FILE,a,b,FACT,dict(index=0,schema=spec))
                for a,b in ((0,text.index(";")),(text.index(";")+1,len(text)-1))
                for spec in ({"type":"object"},{"type":"object"},{"properties":{"wide":{"minLength":10}}})]
        self.assertEqual([x.to_dict() for x in view.decide_many(jobs)],
                         [view.decide(r).to_dict() for r in jobs])
