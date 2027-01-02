"""Boolean decisions, text contributions and feasible calls are distinct."""
from copy import deepcopy
import json
from unittest import TestCase

from jstring.review_context import context_json
from jstring.review_queue import select
from jstring.text_links import tag
from tests.test_choice_words import BASE, BOARD, FACT, PANEL, QUEUE, SRC, page, result


def draw(body,signature="day:bool,x:str",helper="",panel=SRC):
    source = ("from captions import label\n" if helper else "")+"from panel import paint\n"
    source += f"def draw({signature}):\n    "+body.replace("\n","\n    ")+"\n"
    files = {BOARD:source,PANEL:panel}
    if helper:
        files["art/captions.py"] = helper
    return page(files,PANEL,"canvas.emit(title)",dict(BASE,flags="booleans"))


class WordFlags(TestCase):
    def test_control_can_vary_result_or_just_reachability(self):
        for body,mask,controls in (
            ('paint(x if day else "ink")',3,2),
            ('if day:\n    paint(x)',1,2),
            ('paint(x if day and x=="ink" else "ink")',0,3),
            ('paint(x if day and not day else "ink")',0,2)
        ):
            with self.subTest(body=body):
                report = draw(body)
                f = result(report)
                self.assertEqual(f["comparison"],"present" if mask else "absent",f.get("reasons"))
                self.assertEqual((f["booleanMask"],f["guardMasks"],f["dataMasks"]),(2,[controls],[1]))
                self.assertEqual([o["index"] for o in f["origins"]],[1,0])
                self.assertEqual(f["variableMasks"],[mask])
                self.assertEqual(bool(select(report,QUEUE)[0]),bool(mask))

    def test_only_varying_both_can_preserve_reachability(self):
        r = draw('if day and x=="ink" or not day and x=="blue":\n    paint(x)')
        f = result(r)
        self.assertEqual((f["jointOnly"],f["variableMasks"]),([True],[0]))
        self.assertTrue(select(r,QUEUE)[0])
        info = json.loads(context_json(r,queue=QUEUE))["items"][0]["after"]["facts"][FACT]
        self.assertEqual((info["flags"],info["booleanMask"]),("booleans",2))

    def test_boolean_copy_and_assignment_keep_their_own_read_points(self):
        r = draw('a=day\nif day:\n    a=False\npaint("red" if a else "blue")')
        self.assertEqual(result(r)["comparison"],"absent")
        self.assertFalse(select(r,QUEUE)[0])
        r = draw('a=day\nif day:\n    a=True\npaint("red" if a else "blue")')
        self.assertEqual(result(r)["variableMasks"],[1])

    def test_caller_literal_and_open_actual_in_different_calls(self):
        helper = 'def label(t:bool)->str:\n    if t:\n        return "ink"\n    return "blue"\n'
        for expr,expected in (("day",1),("False",0)):
            r = draw(f'paint(label(True)+label({expr}))',helper=helper)
            f = result(r)
            self.assertEqual(f["comparison"],"present" if expected else "absent",f.get("reasons"))
            self.assertEqual((f["booleanMask"],f["variableMasks"]),(expected,[expected]))
            self.assertEqual(bool(select(r,QUEUE)[0]),bool(expected))

    def test_mixed_or_contradictory_types_stay_queued(self):
        for sig,body in (("day:bool,x:str",'paint("red" if x else "blue")'),
                         ("day:bool,x:str","paint(day)"),
                         ("day,x",'paint(x if x else "ink")'),
                         ("day:int,x:str",'paint("ink" if day else "ink")')):
            r = draw(body,sig)
            self.assertEqual(result(r)["comparison"],"unknown")
            self.assertTrue(select(r,QUEUE)[0])

    def test_replay_checks_the_input_partition_and_literal_type(self):
        original = draw('a=day\nif day:\n    a=False\npaint("red" if a else "blue")')
        self.assertFalse(select(original,QUEUE)[0])
        for edit in ("mask","primitive","value","missing"):
            r = deepcopy(original)
            f = result(r)
            if edit=="mask":
                f["booleanMask"] = 0
            elif edit=="primitive":
                next(n for n in f["nodes"] if n.get("primitive")=="boolean")["primitive"] = "text"
            else:
                node = next(n for n in f["nodes"] if "flagValue" in n)
                if edit=="value":
                    node["flagValue"] = 0
                else:
                    del node["flagValue"]
            f["linkTag"] = tag(f)
            self.assertTrue(select(r,QUEUE)[0],edit)
