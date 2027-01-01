"""Pair stable named paths and keep parameterless invocation domains explicit."""
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_queue import select
from tests.test_integer_context import change
from tests.test_review_contract import record


VIEW = "hue.py"
TERM = "emit(t)"
BODY = "def view(t):\n    emit(t)\n"
FIXED = "def draw():\n    view(2)\n"
FREE = "def shade(x):\n    view(x-10)\n"
DOMAIN = dict(minParameter=10,maxParameter=12,callers="snapshot")
OPT = dict(DOMAIN,selection="argument",argument=0,minAllowed=0,maxAllowed=4)


def files(entries,body=BODY):
    return {VIEW:body.encode(),"board.py":("from hue import view\n"+entries).encode()}


def report(old,new,body=BODY,term=TERM,policy=OPT,fact="guarded_range"):
    row = record(VIEW,body,term)
    return review(files(old,body),files(new,body),[row],before_records=[row],whole_match=True,
                  facts=fact,contract=policy)


def observe(body,term,options,fact="condition_state",entry=FIXED):
    start = body.index(term)
    query = Request(VIEW,start,start+len(term),fact,options)
    return Inspector(files(entry,body)).decide(query).answer["facts"][fact]


class NamedRouteChanges(TestCase):
    def test_reorder_and_change_only_one_fixed_entry(self):
        self.assertFalse(select(report(FIXED+FREE,FREE+FIXED),"range-change")[0])
        result = change(report(FIXED+FREE,FREE+FIXED.replace("2","4")))
        self.assertEqual(result["alignment"],"named-routes")
        self.assertEqual((result["same"],result["different"],len(result["routePairs"])),(3,1,2))
        self.assertEqual(result["first"],dict(input=None,change="value",before=2,after=4,
                                               beforeRoute=0,afterRoute=1))

    def test_different_named_paths_cannot_cancel_each_other(self):
        a,b = FIXED,FIXED.replace("draw","write").replace("2","4")
        result = change(report(a+b,a.replace("2","4")+b.replace("4","2")))
        self.assertEqual((result["different"],result["same"]),(2,0))

    def test_only_constant_entry_has_no_numeric_counterexample_input(self):
        diff = change(report(FIXED,FIXED.replace("2","3")))
        self.assertEqual(diff["first"],dict(input=None,change="value",before=2,after=3))
        self.assertEqual((diff["neither"],diff["different"]),(0,1))
        f = observe("def view(t):\n    emit(1 // (t-2))\n","1 // (t-2)",
                    dict(DOMAIN,selection="divisor"),"guarded_range")
        self.assertEqual(f["firstZero"],dict(input=None,route=0))
        self.assertEqual(f["zero"],1)

    def test_no_invented_input_for_truth_and_arrival(self):
        stmt = "if t > 1:\n        emit(t)"
        src = "def view(t):\n    "+stmt+"\n"
        condition = dict(DOMAIN,property="always-true")
        f = observe(src,stmt,condition)
        self.assertEqual((f["trueCount"],f["firstTrue"]),(1,dict(route=0,input=None)))
        bad = dict(DOMAIN,property="differs",operator=">",threshold=1)
        self.assertEqual(observe(src,stmt,bad)["comparison"],"unknown")
        arrival = dict(DOMAIN,property="unreachable")
        f = observe(src,TERM,arrival,entry=FIXED+FREE)
        self.assertEqual((f["reached"],f["notReached"]),(2,2))
        result = change(report(FREE+FIXED,FIXED.replace("2","0")+FREE,src,TERM,arrival,
                               "condition_state"),"condition-change")
        self.assertEqual((result["same"],result["neither"],result["removed"]),(1,2,1))
        self.assertIsNone(result["first"]["input"])

    def test_two_identical_name_chains_or_an_entry_change_stay_queued(self):
        duplicate = ("def paint(x):\n    if x < 12:\n        view(1)\n"
                     "    else:\n        view(2)\n")
        for old,new in ((duplicate,duplicate),(FIXED,FIXED+FREE),
                        (FIXED,FIXED.replace("draw()","draw(x)"))):
            page = report(old,new)
            self.assertEqual(select(page,"range-change")[1]["retainedByReason"],{"alignment":1})
