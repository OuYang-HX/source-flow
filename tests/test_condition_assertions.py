"""An active assertion asks whether any arriving input makes it false."""
from copy import deepcopy
from unittest import TestCase
from jstring.review import review
from jstring.review_queue import select
from jstring.shape_schema import digest
from tests.test_condition_state import FACT, FALSE, ask
from tests.test_review_contract import record


OPT = dict(FALSE,property="can-fail")


class ConditionAssertions(TestCase):
    def test_rust_reparse_keeps_call_offsets_and_line_numbers(self):
        term = "assert!(\n    lift(x) > 0\n  )"
        src = ("// 颜色\nfn lift(x: i32) -> i32 { x + 1 }\nfn draw(x: i32) {\n  "
               "if x < 0 { return; }\n  "+term+";\n}")
        f = ask(src,term,dict(OPT,helpers="locals"),"panel.rs").answer["facts"][FACT]
        self.assertEqual(f["comparison"],"absent",f.get("reasons"))
        self.assertEqual(f["trueCount"],11)
        call, = f["calls"]
        self.assertEqual(call["site"]["line"],6)
        start = src.encode().index(b"lift(x)")
        self.assertEqual(call["site"]["byteOffset"],dict(start=start,end=start+7))

    def test_integer_inputs_show_one_failing_caller(self):
        term = "assert x != 1"
        src = ("def show(x):\n    "+term+"\n"
               "def draw(t):\n    if t > 0:\n        show(t - 3)\n")
        f = ask(src,term,dict(OPT,callers="locals"),"p.py").answer["facts"][FACT]
        self.assertEqual(f["comparison"],"present",f.get("reasons"))
        self.assertEqual((f["falseCount"],f["firstFalse"]),(1,dict(route=0,input=4)))

    def test_messages_disabled_forms_and_custom_bindings_are_not_claimed(self):
        for ext,stmt,src in (
                ("rs","debug_assert!(x > 0)","fn draw(x:i32){ %s; }"),
                ("rs",'assert!(x > 0, "tone")',"fn draw(x:i32){ %s; }"),
                ("rs","other::assert!(x > 0)","fn draw(x:i32){ %s; }"),
                ("py","assert x > 2, 'tone'","def draw(x):\n    %s\n"),
                ("java",'assert x > 0 : "note";',"class Panel {static void draw(int x){ %s }}"),
                ("cpp","assert(x > 0)","void assert(int y){} void draw(int x){ %s; }"),
                ("c","confirm(x > 0)","void draw(int x){ %s; }"),
                ("js","assert(x > 0)","function draw(x){ %s; }")):
            with self.subTest(ext=ext,statement=stmt):
                f = ask(src%stmt,stmt,OPT,"Panel."+ext).answer["facts"][FACT]
                self.assertEqual(f["comparison"],"unknown")
        item = ask("SELECT x FROM paint WHERE x>1","WHERE x>1",dict(OPT,column="x"),"p.sql")
        self.assertEqual(item.reason.value,"invalid_input")

    def test_queue_validates_observation_and_negated_condition(self):
        path,term = "p.c","assert(x >= 1)"
        src = "void draw(int x){ if (x < 1) return; "+term+"; }"
        data = review(None,{path:src.encode()},[record(path,src,term)],whole_match=True,
                      facts=FACT,contract=OPT)
        self.assertFalse(select(data,"condition-state")[0])
        for change in ("term","count","test","unknown"):
            page = deepcopy(data)
            f = page["items"][0]["after"]["facts"][FACT]
            if change=="term":
                f["testSite"] = f["parameter"]
            elif change=="count":
                f["falseCount"] = False
            elif change=="test":
                f["program"][-1]["arguments"][0][1][0] = ">"
            else:
                f["unknownCount"] = 1
            f["evidenceTag"] = digest({k:v for k,v in f.items() if k!="evidenceTag"})
            self.assertTrue(select(page,"condition-state")[0],change)
