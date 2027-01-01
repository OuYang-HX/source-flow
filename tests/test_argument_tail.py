from copy import deepcopy
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select

FACT = "argument_relation"
QUEUE = "argument-relation"
BOX = dict(model="tail",minParameter=0,maxParameter=3,countIndex=0,fixed=1,unit=1,extra=0)


def ask(source,text,ext="py",**options):
    file = "Panel."+ext
    start = source.encode().index(text.encode())
    req = Request(file,start,start+len(text.encode()),FACT,dict(BOX,**options))
    return Inspector({file:source}).decide(req).to_dict()


def fact(source,text,ext="py",**options):
    return ask(source,text,ext,**options)["answer"]["facts"][FACT]


def report(include=False):
    call = "mark(9217-9216, label)"
    src = "def draw(label): "+call
    pos = src.index(call)
    record = dict(file="P.py",text=call,ruleId="draw",range=dict(byteOffset=dict(start=pos,end=len(src))))
    return review(None,{"P.py":src.encode()},[record],whole_match=True,facts=FACT,
                  contract=BOX,include_values=include)


class Demand(TestCase):
    def test_counts_do_not_depend_on_unrelated_values(self):
        for n in (0,1,3,6):
            for unit,extra in ((1,0),(2,1),(3,0)):
                text = "mark(4, n, x"+", color"*n+")"
                src = "def p(x, color):\n    n = 3 - x\n    "+text
                row = fact(src,text,fixed=3,countIndex=1,unit=unit,extra=extra)
                self.assertEqual(row["numeric"]["residual"],n-3*unit-extra)
                self.assertEqual(row["numeric"]["available"],n)
                self.assertEqual(row["tests"],[[True,n>=3*unit+extra]])
                self.assertEqual(row["openParameters"],1)
                self.assertEqual(len(row["tail"]["positions"]),n+3)

    def test_combined_caller_tuples_and_helper_result(self):
        call = "mark(width(x, y), 1, 2)"
        src = ("def width(a, b):\n    k = a + b\n    return k - 1\n"
               "def page(x, y): "+call+"\n"
               "def first(): page(0, 3)\ndef other(): page(2, 0)\n")
        row = fact(src,call)
        self.assertEqual((row["comparison"],row["callerCases"],row["openParameters"]),("absent",2,0))
        self.assertEqual(row["numeric"]["ranges"],[[1,2]])
        self.assertEqual(fact(src.replace("2, 0","2, 2"),call)["comparison"],"present")
        self.assertEqual(fact(src.replace("2, 0","0, 0"),call)["comparison"],"present")

    def test_cpp_before_invocation_is_not_before_sibling_writes(self):
        call = "paint(x, 1, 2, 3)"
        src = "void page(int x){ "+call+"; }"
        self.assertEqual(fact(src,call,"cpp")["comparison"],"absent")
        for prefix,suffix in (("modify(x); ",""),("while (x) { "," }"),("start: "," goto start;"),
                              ("if (x) ","")):
            code = "void page(int x){ "+prefix+call+";"+suffix+" }"
            self.assertEqual(fact(code,call,"cpp")["comparison"],"unknown")
        for text in ("paint(x, change(x))","paint(x, ++x)","paint(x, x=0)"):
            self.assertFalse(fact(src.replace(call,text),text,"cpp")["complete"])

    def test_unknown_is_not_an_empty_suffix(self):
        for text,options in (("mark()",{}),("mark(0)",dict(fixed=2)),("mark(n, *xs)",{}),
                             ("mark(n, color=1)",{}),("mark(n*n, 2)",{}),("mark(n+32767)",{})):
            answer = fact("def p(n,xs): "+text,text,**options)
            self.assertEqual(answer["comparison"],"unknown")
            self.assertNotIn("tail",answer)
        for opts in (dict(fixed=0),dict(fixed=65),dict(countIndex=True),dict(countIndex=1),
                     dict(unit=0),dict(extra=-1),dict(available=1)):
            self.assertEqual(ask("def p(n): mark(n)","mark(n)",**opts)["reason"],"invalid_input")

    def test_redacted_and_full_reports_fail_closed_on_changed_proof(self):
        for include in (True,False):
            data = report(include)
            self.assertFalse(select(data,QUEUE)[0])
            self.assertNotIn(b"9217",context_json(data))
            for field,value in (("fixed",0),("countIndex",True),("positions",[[12,27]]),
                                ("policyTag","e"*64),("evidenceTag","d"*64)):
                copy = deepcopy(data)
                copy["items"][0]["after"]["facts"][FACT]["tail"][field] = value
                self.assertTrue(select(copy,QUEUE)[0])
            if include:
                for field,value in (("available",True),("residual",1),("unit",2),("parameter",[0,4])):
                    copy = deepcopy(data)
                    copy["items"][0]["after"]["facts"][FACT]["numeric"][field] = value
                    self.assertTrue(select(copy,QUEUE)[0])
