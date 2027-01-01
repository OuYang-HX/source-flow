from copy import deepcopy
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_queue import select
from tests.test_review_contract import record

BASE = "package shapes; public class Paper { public void paint(boolean x, boolean y) {} }"
HEADER = "package ui; import shapes.Paper; "
FORM = "public void paint(boolean red, boolean blue)"
BODY = "if(red || blue) {super.paint(blue, red);} if(!red && !blue) return;"
ENTRY = "Sheet.java"
FACT = "class_hierarchy"
RULE = dict(model="parentCall",base="shapes.Paper",method="paint",arity=2)


def sample(body=BODY,form=FORM,*,parent=BASE,extra="",owner="Paper",**opts):
    text = "class Sheet extends "+owner+" { "+form+" { "+body+" } "+extra+" }"
    src = {ENTRY:HEADER+text,"Paper.java":parent}
    offset = len(HEADER.encode())
    return src,text,Request(ENTRY,offset,offset+len(text.encode()),FACT,dict(RULE,**opts))


def answer(*a,**opts):
    src,_,q = sample(*a,**opts)
    return Inspector(src).decide(q).answer["facts"][FACT]


class Parent(TestCase):
    def test_mutually_exclusive_rows_and_fallthrough(self):
        r = answer()
        self.assertEqual(r["comparison"],"present")
        h = r["hook"]
        self.assertEqual((h["missing"],h["fallthrough"]),([0],[1,2,3]))
        self.assertEqual(h["returns"][0]["rows"],[0])
        self.assertEqual(h["calls"][0]["rows"],[1,2,3])
        r = answer("if(red) {return;} super.paint(true, !blue);")
        self.assertEqual(r["hook"]["missing"],[2,3])
        r = answer("if(red){super.paint(red,blue);} if(!red){super.paint(blue,red);}", "@Override "+FORM)
        self.assertEqual(r["comparison"],"absent")

    def test_nearest_implementation_and_no_override(self):
        middle = "class Ink extends Paper { "+FORM+" {} }"
        src,text,q = sample("super.paint(true,false);",owner="Ink")
        src["Ink.java"] = HEADER+middle
        row = Inspector(src).decide(q).answer["facts"][FACT]
        self.assertEqual(row["hook"]["target"]["file"],"Ink.java")
        self.assertEqual(row["baseSite"]["file"],"Paper.java")
        row = answer("",FORM.replace("paint","tint"))
        self.assertIsNone(row["hook"]["override"])
        self.assertEqual(row["hook"]["missing"],[0,1,2,3])

    def test_zero_arguments_and_unrepresentable_methods(self):
        base = BASE.replace("boolean x, boolean y","")
        self.assertEqual(answer("super.paint();","public void paint()",parent=base,arity=0)["comparison"],
                         "absent")
        for changes in (dict(body="super.paint(red);"),dict(body="if (!red) { this.paint(red,blue); }"),
                        dict(body="red=false; super.paint(red,blue);"),dict(body="if (false) { opaque(); }"),
                        dict(extra="public void paint() {}"),dict(parent=BASE.replace("void","final void")),
                        dict(parent=BASE.replace("paint","ink")),dict(form=FORM.replace("boolean red","int red"))):
            self.assertFalse(answer(**changes)["complete"])
        for opts in (dict(arity=True),dict(arity=7),dict(method="a.b")):
            src,_,q = sample(**opts)
            self.assertEqual(Inspector(src).decide(q).to_dict()["reason"],"invalid_input")

    def test_reconstruct_the_exit_partition(self):
        src,selected,_ = sample("if(red) {super.paint(red,blue); return;} super.paint(red,false);")
        result = review(None,{k:v.encode() for k,v in src.items()},[record(ENTRY,src[ENTRY],selected)],
                        whole_match=True,facts=FACT,contract=RULE)
        self.assertFalse(select(result,"class-hierarchy")[0])
        for attr,value in (("target",{}),("ancestor",0),("inputs",True),("missing",[1]),("calls",[]),
                           ("returns",[]),("fallthrough",[3,3])):
            corrupt = deepcopy(result)
            corrupt["items"][0]["after"]["facts"][FACT]["hook"][attr] = value
            self.assertTrue(select(corrupt,"class-hierarchy")[0])
