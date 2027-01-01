"""Qualified observations retain identity and source coordinates across a PR."""
from copy import deepcopy
from unittest import TestCase

from jstring.review_queue import select
from jstring.shape_schema import digest
from tests.test_guarded_range import FACT, ask, draw
from tests.test_integer_change import paired


TERM = "tone+1"
POLICY = dict(selection="capture",receiver="qualified",minParameter=0,maxParameter=6,
              minAllowed=0,maxAllowed=7)


def view(label="canvas.emit"):
    return draw(label+"(3,"+TERM+");")


class ReceiverReview(TestCase):
    def test_whole_and_capture_use_the_same_result(self):
        whole = ask(view(),"canvas.emit(3,tone+1)",dict(POLICY,selection="argument",argument=1)).answer["facts"][FACT]
        capture = ask(view(),TERM,POLICY).answer["facts"][FACT]
        for f in (whole,capture):
            self.assertEqual(f["comparison"],"absent",f.get("reasons"))
            self.assertEqual((f["minimum"],f["maximum"],f["reached"]),(1,7,7))
        self.assertEqual(whole["receiverSite"],capture["receiverSite"])

    def test_receiver_change_is_not_an_aligned_value(self):
        good = paired(view(),view(),TERM,FACT,POLICY)
        for queue in ("guarded-range","range-change"):
            self.assertFalse(select(good,queue)[0])
            for target in ("backup.emit","canvas.copy"):
                different = paired(view(),view(target),TERM,FACT,POLICY)
                self.assertTrue(select(different,queue)[0])
        for field,value in (("operator","::"),("identity","f"*64),("member",{})):
            altered = deepcopy(good)
            f = altered["items"][0]["after"]["facts"][FACT]
            f["receiverSite"][field] = value
            f["evidenceTag"] = digest({k:v for k,v in f.items() if k!="evidenceTag"})
            self.assertTrue(select(altered,"range-change")[0])

    def test_receiver_model_is_explicit_and_requires_an_external_name(self):
        from jstring import Inspector,Request
        for path,src,opts,status in (
            ("Panel.java",view(),dict(POLICY,receiver="auto"),"invalid_input"),
            ("Panel.java",view(),dict(POLICY,selection="value"),"invalid_input"),
            ("Panel.java",view(),dict(POLICY,arithmetic="finite",observer="emit"),"invalid_input"),
            ("Panel.java",view("emit"),POLICY,"unsupported"),
            ("panel.py","def draw(tone):\n    canvas.emit(tone+1)\n    canvas = tone\n",POLICY,"unsupported"),
        ):
            i = src.index(TERM)
            result = Inspector({path:src}).decide(Request(path,i,i+len(TERM),FACT,opts))
            self.assertEqual(result.reason.value,status)
