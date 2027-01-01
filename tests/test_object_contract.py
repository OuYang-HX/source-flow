from copy import deepcopy
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_queue import select
from jstring.review_context import context_json
from tests.test_review_contract import record

FACT = "object_contract"
QUEUE = "object-contract"
RULE = dict(model="defaultFields",index=0,flow=dict(helpers="direct",booleanInputs=[0]))
PAGE = "studio/Page.java"
TYPES = {"art/Ink.java":"package art; public final class Ink implements java.io.Serializable {}",
         "art/Tile.java":"package art; import java.io.Serializable; public final class Tile implements Serializable "
                         "{ private final Frame edge = new Frame(); }",
         "art/Frame.java":"package art; final class Frame { final int width = 2; }"}


def sample(expr="new Tile()",prefix="",extra="",types=TYPES,method="book.keep",**opts):
    call = method+"("+expr+")"
    code = ("package studio; import art.Tile; import art.Ink; class Page { "+extra+
            " static void paint(boolean day, Book book) { "+prefix+call+"; } }")
    start = code.index(call)
    files = dict(types,**{PAGE:code})
    return files,call,Request(PAGE,start,start+len(call),FACT,dict(RULE,**opts))


def ask(*args,**opts):
    files,_,q = sample(*args,**opts)
    return Inspector(files).decide(q)


def fact(*args,**opts):
    return ask(*args,**opts).answer["facts"][FACT]


def review_for(**opts):
    files,call,_ = sample(**opts)
    return review(None,{p:v.encode() for p,v in files.items()},[record(PAGE,files[PAGE],call)],
                  whole_match=True,facts=FACT,contract=RULE)


class Fields(TestCase):
    def test_default_edges_and_transient_construction(self):
        answer = fact()
        self.assertEqual(answer["matching"],[0,1])
        self.assertEqual([p["file"] for p in answer["witness"]],[PAGE,"art/Tile.java","art/Frame.java"])
        for flag in ("static","transient"):
            sources = TYPES.copy()
            sources["art/Tile.java"] = sources["art/Tile.java"].replace("private","private "+flag)
            self.assertEqual(fact(types=sources)["comparison"],"absent")
            del sources["art/Frame.java"]
            self.assertEqual(fact(types=sources)["comparison"],"unknown")

    def test_rebinding_and_aliases(self):
        f = fact("x","final Tile a = new Tile(); Object x = a; if (day) { x = new Ink(); } ")
        self.assertEqual(f["matching"],[0])
        f = fact("x","Tile a = new Tile(); Object x = a; a = null; if (day) { return; } ")
        self.assertEqual((f["matching"],f["reached"]),([0],[0]))
        self.assertEqual(fact("null")["comparison"],"absent")
        self.assertEqual(fact("new art.Ink()")["comparison"],"absent")

    def test_cross_file_factory_arguments_and_position(self):
        types = {**TYPES,"studio/Paints.java":"package studio; import art.Ink; import art.Tile; "
                 "class Paints { static Object wash(boolean flag) { return flag ? new Ink() : new Tile(); } }"}
        f = fact('"layer", Paints.wash(day)',types=types,index=1)
        self.assertEqual(f["matching"],[0])
        self.assertEqual(f["helpers"][0]["target"]["file"],"studio/Paints.java")
        self.assertEqual(f["witness"][0]["file"],"studio/Paints.java")

    def test_ambiguous_or_custom_closure(self):
        for changes in (dict(extra="static class Tile {}"),dict(method="factory().keep"),
                        dict(expr="book.value"),dict(expr="new Tile(1)"),dict(prefix="if (true) {return;} "),
                        dict(expr="unseen()")):
            f = fact(**changes)
            self.assertFalse(f["complete"])
            self.assertNotIn("classes",f)
        for tail in ("private void writeObject() {}", "private int x = 0;", "final Ink c = null;"):
            t = {**TYPES,"art/Ink.java":"package art; public final class Ink implements java.io.Serializable { "+tail+" }"}
            self.assertEqual(fact("new Ink()",types=t)["comparison"],"unknown")
        for opts in (dict(index=True),dict(model="none"),dict(flow=dict(booleanInputs=[0,0],helpers="direct"))):
            self.assertEqual(ask(**opts).to_dict()["reason"],"invalid_input")

    def test_no_false_deferral_after_evidence_damage(self):
        src = review_for(expr="day ? new Ink() : null")
        self.assertFalse(select(src,QUEUE)[0])
        self.assertTrue(context_json(review_for(),queue=QUEUE))
        for key,value in (("routes",[]),("classes",[]),("matching",[1]),("inputs",True),("reached",[0]),
                          ("evidenceTag","f"*64),("flow",dict(helpers="direct",booleanInputs=[False]))):
            modified = deepcopy(src)
            modified["items"][0]["after"]["facts"][FACT][key] = value
            self.assertTrue(select(modified,QUEUE)[0])
