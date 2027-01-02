"""Path-specific responses under an explicit handler-entry assumption."""
from copy import deepcopy
import json
from unittest import TestCase

from jstring.handler_response import bind
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from jstring.shape_schema import digest
from tests.test_review_contract import record


NAME,QUEUE = "handler_response","handler-response"


def page(ext,src,clause,prop="silent"):
    path = "Board."+ext
    return review(None,{path:src.encode()},[record(path,src,clause)],whole_match=True,
                  facts=NAME,contract=dict(property=prop,action="note"))


def js(body,prop="silent",parameters="day,wide"):
    handler = "catch(ex){"+body+"}"
    src = "function draw("+parameters+"){\ntry { sketch(); }\n"+handler+"\n}"
    return page("js",src,handler,prop)


def result(report):
    return report["items"][0]["after"]["facts"][NAME]


class HandlerResponse(TestCase):
    def test_normal_silence_and_explicit_exits_are_different_questions(self):
        body = "if(day)note(ex); else if(wide)return; else throw ex;"
        r = js(body)
        f = result(r)
        self.assertEqual((f["rows"],f["reported"],f["normal"],f["returns"],f["rethrows"]),
                         (4,2,2,1,1))
        self.assertEqual((f["silent"],f["unreported"],f["firstUnreported"]),(0,2,[False,False]))
        self.assertFalse(select(r,QUEUE)[0])
        self.assertTrue(select(js(body,"unreported"),QUEUE)[0])

    def test_mutually_exclusive_tests_and_partial_coverage(self):
        body = "if(day && wide){note();} if(!day || !wide){note(ex);}"
        f = result(js(body))
        self.assertEqual((f["reported"],f["silent"]),(4,0))
        self.assertEqual([r["reached"] for r in f["actionSites"]],[1,3])
        r = js("if(day && !wide){note();} if(!day)return;")
        info = json.loads(context_json(r,queue=QUEUE))["items"][0]["after"]["facts"][NAME]
        self.assertEqual((info["firstSilent"],info["reported"],info["silent"]),([True,True],1,1))

    def test_empty_placeholders_do_not_hide_structural_branches(self):
        self.assertTrue(result(js("/* intentionally blank */;;","empty"))["empty"])
        f = result(js("if(day){} else {;}","empty"))
        self.assertEqual((f["empty"],f["silent"]),(False,4))
        h = "except Exception as err:\n        pass\n        ..."
        src = "def draw():\n    try:\n        sketch()\n    "+h+"\n"
        f = result(page("py",src,h))
        self.assertEqual((f["empty"],f["firstSilent"],f["rows"]),(True,[],1))

    def test_rethrow_or_handled_on_every_branch(self):
        for ext,head,h,tail in (
            ("cpp","void draw(bool day){try{sketch();}","catch(...){if(day)note();else throw;}","}"),
            ("java","class Board{static void draw(boolean day){try{sketch();}",
             "catch(Exception ex){if(day){note(ex);}else{throw ex;}}","}}"),
            ("py","def draw(day: bool):\n    try:\n        sketch()\n    ",
             "except Exception as ex:\n        if day:\n            note(ex)\n        else:\n            raise",
             "\n    finally:\n        finish()\n")):
            with self.subTest(ext=ext):
                f = result(page(ext,head+h+tail,h))
                self.assertEqual(f["comparison"],"absent",f["reasons"])
                self.assertEqual((f["reported"],f["rethrows"]),(1,1))

    def test_unsupported_action_or_binding_and_explicit_exhaustion(self):
        for r in (js("note(other);"),js("ex.note();"),js("if(unknown){note();}"),
                  js("day=false; note();"),js("throw other;"),js("retry();"),
                  js("note();",parameters="ex"),js("note();",parameters="note")):
            self.assertEqual(result(r)["comparison"],"unknown")
            self.assertTrue(select(r,QUEUE)[0])
        self.assertEqual(result(js("note();",parameters=",".join("p"+str(i) for i in range(13))))["status"],
                         "exhausted")
        for action in ("","x.y",4,[]):
            with self.assertRaises(ValueError):
                bind(dict(property="empty",action=action))

    def test_replay_needs_matching_calls_masks_and_locations(self):
        r = js("if(day)note(ex); if(!day)note();")
        self.assertFalse(select(r,QUEUE)[0])
        for defect in ("edge","order","mask","test","binding","action"):
            bad = deepcopy(r)
            f = result(bad)
            if defect=="edge":
                f["program"][0]["then"] = []
            elif defect=="order":
                f["program"].reverse()
            elif defect=="mask":
                f["reported"] = 2
            elif defect=="test":
                f["program"][1]["test"] = ["input",0]
            elif defect=="action":
                f["program"][0]["then"][0]["action"] = f["binding"]
            else:
                f["binding"] = None
            del f["evidenceTag"]
            f["evidenceTag"] = digest(f)
            self.assertTrue(select(bad,QUEUE)[0],defect)
