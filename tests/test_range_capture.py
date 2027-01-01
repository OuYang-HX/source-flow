"""Ast-grep captures bind to the complete argument, including on both PR sides."""
from copy import deepcopy
from unittest import TestCase
from examples import shade_capture as demo
from jstring.review import review
from jstring.review_queue import select
from jstring.shape_schema import digest
from tests.test_guarded_range import FACT, LIMITS, ask
from tests.test_review_contract import record

OPT = dict(LIMITS,selection="capture")


def row(src):
    text = src.decode()
    out = record(demo.FILE,text,"emit(2, next(x))","shade-selection")
    capture = record(demo.FILE,text,"next(x)")
    out["metaVariables"]["single"]["SHADE"] = dict(text="next(x)",range=capture["range"])
    return out


class CapturedRange(TestCase):
    def test_change_only_in_caller(self):
        result = demo.compare([row(demo.BEFORE)],[row(demo.AFTER)])
        group, = result["groups"]
        item, = group["report"]["items"]
        before,after = (item[side]["facts"][FACT] for side in ("before","after"))
        self.assertEqual((before["comparison"],before["reached"],before["above"]),("absent",8,0))
        self.assertEqual((after["comparison"],after["reached"],after["above"]),("present",9,1))
        self.assertEqual(after["argumentIndex"],1)
        self.assertTrue(select(group["report"],"guarded-range")[0])

    def test_language_arguments_and_nested_expressions(self):
        from tests.test_range_helper_languages import DRAWINGS,CALL
        for ext,src in DRAWINGS.items():
            with self.subTest(ext=ext):
                source = src.replace(CALL,"emit(12, lift(x), 30)")
                fact = ask(source,"lift(x)",dict(OPT,helpers="locals"),"Palette."+ext).answer["facts"][FACT]
                self.assertEqual(fact["comparison"],"absent",fact.get("reasons"))
                self.assertEqual((fact["argumentIndex"],fact["reached"]),(1,8))

    def test_only_exact_argument_and_direct_call(self):
        for value,term in (("2 + 3","3"),("2 + 3","emit(2 + 3)"),("2, missing(x)","2"),
                           ("next(3)","3"),("2 + 3","emit")):
            src = "class Palette { static void paint(int x) { emit("+value+"); } }"
            self.assertEqual(ask(src,term,OPT).answer["facts"][FACT]["comparison"],"unknown")
        src = "class Palette { static void draw(int x) { emit(2, 3); } }"
        self.assertEqual(ask(src,"3",dict(OPT,argument=1)).reason.value,"invalid_input")

    def test_tampering_cannot_move_the_selection_to_a_sibling(self):
        src = "class Palette { static void draw(int x) { emit(1, 1); } }"
        path = "Palette.java"
        original = review(None,{path:src.encode()},[record(path,src,"1")],captures="X",
                          facts=FACT,contract=OPT)
        self.assertFalse(select(original,"guarded-range")[0])
        for change in ("ordinal","bool","span","missing","arguments"):
            data = deepcopy(original)
            f = data["items"][0]["after"]["facts"][FACT]
            if change=="ordinal":
                f["argumentIndex"] = 0
            elif change=="bool":
                f["argumentIndex"] = True
            elif change=="span":
                f["callSite"]["byteOffset"]["end"] -= 1
            elif change=="missing":
                del f["callSite"]
            else:
                f["program"][0]["locations"].reverse()
            f["evidenceTag"] = digest({k:v for k,v in f.items() if k!="evidenceTag"})
            self.assertTrue(select(data,"guarded-range")[0],change)
