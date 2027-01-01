"""Conditional acceptance and privacy across the two input orderings."""
from copy import deepcopy
import json
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from tests.test_review_contract import record


FACT = "text_acceptance"
QUEUE = "text-acceptance"
NAME = "Paint.py"
SRC = """def paint(day):
    ink = "Ochre" if day else "dusk"
    draw(ink)
"""
CASE = "CASE WHEN lit IS NULL THEN 'Ochre' ELSE 'dusk' END"
OPTIONS = dict(actual=dict(kind="allow",case="ascii",words=["ochre"]),
               expected=dict(kind="pattern",pattern="dusk"), relation="different")


def example(sql=False, src=SRC, **overrides):
    if sql:
        file, src, item = "Drawing.sql", "SELECT " + CASE + " AS x FROM pad;", CASE
    else:
        file, item = NAME, "ink"
    options = dict(OPTIONS, **overrides)
    mark = record(file,src,item,start=src.rindex(item))
    return review(None,{file:src.encode()},[mark],captures="X",facts=FACT,contract=options)


def fact(p):
    return p["items"][0]["after"]["facts"][FACT]


def ask(opts):
    start = SRC.index("ink)")
    return Inspector({NAME:SRC}).decide(Request(NAME,start,start+3,FACT,opts))


class AcceptanceTests(TestCase):
    def test_reachable_rows_and_directions(self):
        for direction, disputed in (("different",[0,1]), ("excess",[1]), ("missing",[0])):
            p = example(relation=direction)
            f = fact(p)
            self.assertEqual((f["actualRows"],f["expectedRows"],f["disputed"]), ([1],[0],disputed))
            self.assertEqual(select(p, QUEUE)[0],p["items"])
            for data in (json.dumps(p),context_json(p,queue=QUEUE).decode()):
                self.assertNotIn("ochre",data.lower())
                self.assertNotIn("dusk",data)

    def test_sql_null_and_non_sql_null_policy(self):
        opts = dict(sql=True,relation="excess")
        p = example(**opts,nulls="possible")
        self.assertEqual(fact(p)["disputed"],[2])
        p = example(**opts,nulls="absent")
        self.assertFalse(select(p,QUEUE)[0])
        for p in (example(sql=True), example(nulls="absent")):
            self.assertFalse(fact(p)["complete"])
            self.assertTrue(select(p, QUEUE)[0])

    def test_disjoint_reached_and_excluded_paths(self):
        src = SRC.replace("    draw(ink)", "    if day:\n        draw(ink)")
        p = example(src=src, relation="missing")
        self.assertEqual(fact(p)["excluded"], [0])
        self.assertFalse(select(p, QUEUE)[0])
        original = example(expected=dict(kind="deny",case="exact",words=["dusk"]))
        self.assertFalse(select(original,QUEUE)[0])
        for action in (lambda f:f.update(inputs=True), lambda f:f.update(actualRows=[True]),
                       lambda f:f.update(expectedRows=[]), lambda f:f.update(disputed=[1]),
                       lambda f:f.update(excluded=[1]),lambda f:f["evidence"].clear()):
            bad=deepcopy(original)
            action(fact(bad))
            self.assertTrue(select(bad,QUEUE)[0])

    def test_contract_snapshot_and_answer_isolation(self):
        opts = deepcopy(OPTIONS)
        def points():
            opts["actual"]["words"].clear()
            yield record(NAME,SRC,"ink",start=SRC.rindex("ink"))
        p=review(None,{NAME:SRC.encode()},points(),captures="X",facts=FACT,contract=opts)
        self.assertEqual(fact(p)["actualRows"], [1])
        v=Inspector({NAME:SRC})
        start=SRC.rindex("ink")
        jobs=[Request(NAME,start,start+3,FACT,dict(OPTIONS,relation=k))
              for k in ("different","missing","excess")]
        replies=v.decide_many(jobs)
        self.assertEqual([r.to_dict() for r in replies],[v.decide(q).to_dict() for q in jobs])
        replies[0].answer["facts"][FACT]["actualRows"].clear()
        self.assertEqual(replies[1].answer["facts"][FACT]["actualRows"],[1])

    def test_rejected_contracts_are_explicit(self):
        for actual in (None, False, dict(kind="pattern",pattern="a**"),
                       dict(kind="deny",words=[],case="ascii"),
                       dict(kind="allow",words=["q"]*33,case="exact"),
                       dict(kind="allow",words=["x"],case="unicode"),
                       dict(kind="pattern",pattern=["ink"])):
            self.assertEqual(ask(dict(OPTIONS,actual=actual)).reason.value,"invalid_input")
