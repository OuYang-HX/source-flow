from copy import deepcopy
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_queue import select
from jstring.review_context import context_json

FILE = "Page.sql"
FACT = "argument_relation"
QUEUE = "argument-relation"
BOX = dict(model="window",entry="sheet",dialect="postgresql",nulls="excluded",minParameter=0,maxParameter=3)


def request(text,*,head="SELECT ",end=" FROM canvas AS sheet(x,y);",**opts):
    sql = head+text+end
    a,b = len(head.encode()),len((head+text).encode())
    return sql,Request(FILE,a,b,FACT,dict(BOX,**opts))


def query(*args,**opts):
    sql,q = request(*args,**opts)
    return Inspector({FILE:sql}).decide(q).to_dict()


def fact(*args,**opts):
    return query(*args,**opts)["answer"]["facts"][FACT]


def report(text,include=False):
    sql,q = request(text)
    a = sql.index(text)
    row = dict(file=FILE,ruleId="layout",text=text,range=dict(byteOffset=dict(start=a,end=a+len(text))))
    return review(None,{FILE:sql.encode()},[row],whole_match=True,facts=FACT,
                  include_values=include,contract=BOX)


class Arguments(TestCase):
    def test_lineage_and_interval_are_both_needed(self):
        r = fact("brush(w, 5-w, 5)",head="WITH items AS (SELECT x + 2 AS w FROM paper AS sheet(x,y)) SELECT ",
                 end=" FROM items;")
        self.assertEqual((r["comparison"],r["numeric"]["independentMinimum"]),("absent",-3))
        self.assertEqual(r["numeric"]["ranges"],[[2,5],[0,3],[5,5]])
        self.assertEqual(r["openParameters"],1)
        self.assertEqual(fact("brush(x, 3-y, 3)")["comparison"],"present")
        self.assertEqual(fact("brush(x, 3-x, 3)")["comparison"],"absent")
        self.assertEqual(fact("brush(1, 3, 3)")["comparison"],"present")

    def test_other_relations_share_the_domain(self):
        for call,opts in (("brush(x, x+1)",dict(model="index")),
                          ("brush(x, 1+2*x)",dict(model="storage",unit=2,extra=1)),
                          ("brush(x+y, x, y)",dict(model="linear",forms=[[1,-1,-1,0]])),
                          ("brush(x*y, 9)",dict(model="multiaffine",forms=[[-1,1,0]])),
                          ("brush(x, 1, 2, 3)",dict(model="tail",fixed=1,countIndex=0,unit=1,extra=0))):
            with self.subTest(text=call):
                r = fact(call,**opts)
                self.assertEqual(r["comparison"],"absent")
                self.assertEqual(r["scope"],"sql-projection-components")

    def test_explicit_boundary_and_plain_outer_invocation(self):
        text = "brush(x, 3-x, 3)"
        for opts in (dict(end=" FROM canvas AS sheet(x,x);"),dict(end=" FROM sheet;"),
                     dict(end=" FROM canvas AS other(x,y);"),dict(end=" FROM canvas AS sheet(x,y) WHERE x>0;"),
                     dict(head="SELECT line(",end=") FROM canvas AS sheet(x,y);"),
                     dict(end=" FROM canvas AS sheet(z,y);")):
            self.assertEqual(fact(text,**opts)["comparison"],"unknown")
        for opts in (dict(nulls="ok"),dict(entry="a.b"),dict(dialect="other")):
            self.assertEqual(query(text,**opts)["reason"],"invalid_input")
        for call in ("sum(x, 3-x, 3)","brush(?, 3-x, 3)","brush(x, 2, cast(3 as int))"):
            self.assertFalse(fact(call)["complete"])

    def test_replay_binds_input_positions_and_definitions(self):
        for show in (False,True):
            src = report("brush(x, 12345-x, 12345)",show)
            self.assertFalse(select(src,QUEUE)[0])
            self.assertNotIn(b"12345",context_json(src))
            for key,value in (("bindingTag","f"*64),("projectionTag","a"*64),("parameters",[]),
                              ("scope","snapshot-return-components"),("invocations",1)):
                broken = deepcopy(src)
                broken["items"][0]["after"]["facts"][FACT][key] = value
                self.assertTrue(select(broken,QUEUE)[0])
            broken = deepcopy(src)
            node = broken["items"][0]["after"]["facts"][FACT]["nodes"][0]
            del node["edges"][0]["definition"]
            self.assertTrue(select(broken,QUEUE)[0])
        self.assertTrue(select(report("brush(x, 2, 3)"),QUEUE)[0])
