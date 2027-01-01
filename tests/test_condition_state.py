"""A branch predicate is classified only over actual arriving input values."""
from copy import deepcopy
from unittest import TestCase
from jstring import Inspector, Request
from jstring.review import review
from jstring.review_queue import select
from jstring.shape_schema import digest
from tests.test_review_contract import record

FACT = "condition_state"
FALSE = dict(property="always-false",minParameter=-10,maxParameter=10)
TRUE = dict(FALSE,property="always-true")


def ask(src,selected,policy=FALSE,path="Panel.java"):
    start = src.encode().index(selected.encode())
    return Inspector({path:src}).decide(Request(path,start,start+len(selected.encode()),FACT,policy))


def paint(prefix,stmt):
    return "class Panel {static void paint(int x){"+prefix+stmt+"}}"


class ConditionState(TestCase):
    def test_filtered_inputs_and_vacuity(self):
        stmt = "if (x < 0) { emit(x); }"
        src = paint("if (x < 1) return;",stmt)
        f = ask(src,stmt).answer["facts"][FACT]
        self.assertEqual(f["comparison"],"present",f.get("reasons"))
        self.assertEqual((f["trueCount"],f["falseCount"],f["firstFalse"]),(0,10,dict(input=1)))
        src = paint("if (x <= 10) return;",stmt)
        self.assertEqual(ask(src,stmt).reason.value,"unsupported")

    def test_callers_and_helpers_reach_both_results(self):
        stmt = "if (inc(t) > 0) { emit(t); }"
        src = ("class Panel { static int inc(int x){return x + 1;} static void view(int t){"+stmt+"}"
               "static void warm(int x){ if(x > 2){view(x);} }"
               "static void cool(int x){ if(x < 0){view(x);} }}")
        policy = dict(TRUE,callers="locals",helpers="locals")
        f = ask(src,stmt,policy).answer["facts"][FACT]
        self.assertEqual(f["comparison"],"absent",f.get("reasons"))
        self.assertEqual((f["trueCount"],f["falseCount"],f["reachedByRoute"]),(8,10,[8,10]))
        self.assertEqual(f["firstTrue"],dict(route=0,input=3))
        self.assertEqual(f["firstFalse"],dict(route=1,input=-10))
        path = "Panel.java"
        page = review(None,{path:src.encode()},[record(path,src,stmt)],facts=FACT,
                      whole_match=True,contract=policy)
        self.assertFalse(select(page,"condition-state")[0])

    def test_sql_unknown_is_a_truth_value(self):
        stmt = "WHERE x NOT IN (2, NULL, 3)"
        src = "SELECT x FROM palette "+stmt
        f = ask(src,stmt,dict(FALSE,column="x"),"panel.sql").answer["facts"][FACT]
        self.assertEqual(f["comparison"],"absent",f.get("reasons"))
        self.assertEqual((f["trueCount"],f["falseCount"],f["unknownCount"]),(0,2,19))
        self.assertEqual(f["firstUnknown"],dict(input=-10))
        stmt = "WHERE x < 0 AND x >= 0"
        src = "SELECT x FROM palette "+stmt
        self.assertEqual(ask(src,stmt,dict(FALSE,column="x"),"panel.sql").answer["facts"][FACT]["comparison"],"present")

    def test_invalid_declarations_and_unsupported_predicates(self):
        stmt = "if (opaque(x)) { emit(x); }"
        src = paint("",stmt)
        self.assertEqual(ask(src,stmt).reason.value,"unsupported")
        for opt in (dict(FALSE,property="true"),dict(TRUE,minParameter=False),
                    dict(TRUE,helpers=True),dict(FALSE,column="x",helpers="locals")):
            self.assertEqual(ask(src,stmt,opt).reason.value,"invalid_input")

    def test_queue_requires_partitions_and_consistent_truth_counts(self):
        for key,policy,term,path,template in (
                ("code",FALSE,"if (x < 0) { emit(x); }","Panel.java",lambda t:paint("",t)),
                ("sql",dict(TRUE,column="x"),"WHERE x < 0","p.sql",lambda t:"SELECT x FROM ink "+t)):
            src = template(term)
            data = review(None,{path:src.encode()},[record(path,src,term)],whole_match=True,
                          facts=FACT,contract=policy)
            self.assertFalse(select(data,"condition-state")[0])
            for change in ("true","counter","partition","policy","witness"):
                page = deepcopy(data)
                f = page["items"][0]["after"]["facts"][FACT]
                if change=="true":
                    f["trueCount"] = 0
                elif change=="counter":
                    f["firstFalse"]["input"] = -2
                elif change=="partition":
                    f["pieces"].pop()
                elif change=="policy":
                    f["policy"]["maxParameter"] += 1
                elif key=="code":
                    f["program"][0]["arguments"][0][1][0] = ">"
                else:
                    f["filter"]["falseRanges"].clear()
                f["evidenceTag"] = digest({k:v for k,v in f.items() if k!="evidenceTag"})
                self.assertTrue(select(page,"condition-state")[0],change)
