"""An input can select the output without occurring in the output."""
from copy import deepcopy
from itertools import product
import json
from unittest import TestCase

from jstring.review_context import context_json
from jstring.review_queue import select
from jstring.shape_schema import digest
from jstring.text_links import tag
from tests.test_linked_guard_review import BOARD, FACT, OPTIONS, PANEL, QUEUE, SRC, page, result


BASE = dict(OPTIONS,joins="paths")
PREFIX = 'a="b"\nif x=="r":\n    a=x\n'


def caption(body,panel=SRC,**options):
    source = "from panel import paint\ndef draw(x,y):\n    "+body.replace("\n","\n    ")+"\n"
    return page({BOARD:source,PANEL:panel},PANEL,"canvas.emit(title)",dict(BASE,**options))


class ChoiceWords(TestCase):
    def test_all_two_input_truth_tables_with_implicit_selection(self):
        for values in product("rs",repeat=4):
            a,b,c,d = values
            text = f"""if x=="r":
    if y=="r":
        key="{a}"
    else:
        key="{b}"
else:
    if y=="r":
        key="{c}"
    else:
        key="{d}"
paint(key)"""
            report = caption(text)
            f = result(report)
            varies = len(set(values))>1
            self.assertEqual(f["comparison"],"present" if varies else "absent",f.get("reasons"))
            self.assertEqual(f["dataMasks"],[0])
            self.assertEqual(f["guardMasks"],[3])
            effects = (a!=c or b!=d, a!=b or c!=d)
            expected = sum(1<<i for i,t in enumerate(f["origins"]) if effects[t["index"]])
            self.assertEqual(f["variableMasks"],[expected],values)
            self.assertEqual(bool(select(report,QUEUE)[0]),varies)

    def test_a_later_text_test_reads_the_actual_join(self):
        for gate in ('a=="r"','"n"+a=="nr"','a=="b"'):
            report = caption(PREFIX+f'if {gate}:\n    paint(a)')
            f = result(report)
            self.assertEqual(f["comparison"],"absent",f.get("reasons"))
            self.assertFalse(select(report,QUEUE)[0])
        report = caption(PREFIX+'paint(a)',panel='def paint(title):\n    if title=="b":\n        canvas.emit(title)\n')
        self.assertFalse(select(report,QUEUE)[0],result(report).get("reasons"))

    def test_length_filter_after_a_caller_join(self):
        report = caption(PREFIX.replace('"b"','"blue"')+'paint(a)',
                         panel='def paint(title):\n    if len(title)==4:\n        canvas.emit(title)\n')
        self.assertEqual(result(report)["comparison"],"absent")
        self.assertFalse(select(report,QUEUE)[0])

    def test_same_opaque_copy_on_both_arms(self):
        body = 'if x=="r":\n    a="b"+y\nelse:\n    a="b"+y\npaint(a)'
        f = result(caption(body))
        self.assertEqual(f["comparison"],"present")
        names = [origin["index"] for origin in f["origins"]]
        self.assertEqual(f["variableMasks"],[1 << names.index(1)])
        f = result(caption(body.replace('"b"+y','"a"+y',1)))
        self.assertEqual(f["variableMasks"],[3])

    def test_nested_guard_must_not_read_an_unreached_write(self):
        body = """a = "rose"
if x=="r":
    b = "a"
    if y=="s":
        b = "b"
    if b=="b":
        a = "rose"
paint(a)"""
        r = caption(body)
        self.assertEqual(result(r)["comparison"],"absent",result(r).get("reasons"))
        self.assertFalse(select(r,QUEUE)[0])

    def test_transcript_replay_binds_read_and_definition_to_their_blocks(self):
        r = caption(PREFIX.replace('"b"','"r"')+'paint(a)')
        self.assertFalse(select(r,QUEUE)[0])
        for change in ("missing","outside","redirect","condition","premature","spoof"):
            with self.subTest(change=change):
                bad = deepcopy(r)
                f = result(bad)
                flow = f["guards"]["routes"][0]["flow"]
                use, = flow["reads"]
                if change=="missing":
                    flow["reads"].clear()
                elif change=="outside":
                    use["node"] = len(f["nodes"])
                elif change=="redirect":
                    use["definitions"].reverse()
                elif change=="condition":
                    next(s for s in flow["steps"] if "test" in s)["test"] = "1"
                elif change=="premature":
                    use["at"] = 0
                else:
                    del f["joins"]
                f["identityTag"] = digest([f["proof"],f["guards"],f["roots"],f["policy"]])
                f["linkTag"] = tag(f)
                self.assertTrue(select(bad,QUEUE)[0])

    def test_context_has_file_and_alternative_write_lines(self):
        r = caption(PREFIX+'paint(a)')
        data = json.loads(context_json(r,queue=QUEUE))
        f = data["items"][0]["after"]["facts"][FACT]
        self.assertEqual(f["joins"],"paths")
        self.assertEqual(f["joinedReads"],[dict(file=BOARD,line=6,definitionLines=[3,5])])
