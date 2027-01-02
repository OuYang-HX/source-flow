"""Replay guard observations in their own stack frames, including condition-only inputs."""
from copy import deepcopy
from itertools import product
import json
from unittest import TestCase

from jstring.review_context import context_json
from jstring.review_queue import select
from jstring.text_links import tag
from tests.test_argument_language import BASE, FACT, QUEUE
from tests.test_linked_word_review import page
from tests.test_word_conditions import result


PANEL = "art/panel.py"
BOARD = "art/board.py"
SRC = "def paint(title):\n    canvas.emit(title)\n"
OPTIONS = dict(inputs="open",model="text",question="changes",selection="sequence",
               linkage="snapshot",receiver="qualified",conditions="linked")


def report(test,options=OPTIONS,title="x",panel=SRC):
    board = f"from panel import paint\ndef draw(x,y):\n    if {test}:\n        paint({title})\n"
    return page({BOARD:board,PANEL:panel},PANEL,"canvas.emit(title)",options)


class LinkedGuardReview(TestCase):
    def test_each_nonempty_relation_across_a_file_boundary(self):
        # A choice of two words on the caller side. Only x reaches the output.
        pairs = list(product("ab",repeat=2))
        options = dict(OPTIONS,identity="joint",letters="ab")
        for flags in range(1,16):
            relation = [row for i,row in enumerate(pairs) if flags & (1<<i)]
            test = " or ".join(f'(x=="{x}" and y=="{y}")' for x,y in relation)
            r = report(test,options)
            f = result(r)
            varying = len({x for x,y in relation})>1
            alone = any((a,y) in relation and (b,y) in relation for a,b,y in [("a","b","a"),("a","b","b")])
            self.assertEqual(f["comparison"],"present" if varying else "absent",f.get("reasons"))
            self.assertEqual((f["dataMasks"],f["guardMasks"],f["variableMasks"]),([1],[3],[int(alone)]))
            self.assertEqual(f["jointOnly"],[varying and not alone])
            self.assertEqual(bool(select(r,QUEUE)[0]),varying)

    def test_length_condition_and_named_input(self):
        r = report('x.startswith("a") and len(x) == 1')
        f = result(r)
        self.assertEqual(f["comparison"],"absent",f.get("reasons"))
        self.assertEqual(f["lengthUnit"],"scalar")
        self.assertFalse(select(r,QUEUE)[0])
        policy = dict(OPTIONS,entryFile=BOARD,entry="draw",inputMask=2)
        del policy["inputs"]
        named = report('y == "r"',policy)
        self.assertEqual(result(named)["comparison"],"absent")
        self.assertFalse(select(named,QUEUE)[0])

    def test_observer_language_and_character_property(self):
        options = dict(BASE,selection="sequence",linkage="snapshot",conditions="linked",receiver="qualified")
        fixed = report('x == "~"',options)
        self.assertEqual(result(fixed)["outcomes"],["always"])
        self.assertFalse(select(fixed,QUEUE)[0])
        varying = report('x == "~" or x == "x"',options)
        self.assertTrue(select(varying,QUEUE)[0])
        info = json.loads(context_json(varying,queue=QUEUE))["items"][0]["after"]["facts"][FACT]
        self.assertEqual(info["guardSites"],[dict(file=BOARD,line=3)]*2)
        self.assertNotIn("canvas.emit",str(info))

    def test_incomplete_or_moved_receipts_never_defer(self):
        original = report('x == "r"')
        self.assertFalse(select(original,QUEUE)[0])
        for part in ("routes","owner","site","count","invocation","node","mask"):
            r = deepcopy(original)
            f = result(r)
            guards = f["guards"]
            routes = guards["routes"]
            if part=="routes":
                routes.pop()
            elif part=="owner":
                routes[0]["owner"] = routes[-1]["owner"]
            elif part=="site":
                guards["tests"][0]["site"]["file"] = PANEL
            elif part=="count":
                routes[0]["count"] = 0
            elif part=="invocation":
                routes[0]["invocation"] = False
            elif part=="node":
                guards["tests"][0]["node"] = len(f["nodes"])
            else:
                f["guardMasks"] = [0]
            f["linkTag"] = tag(f)
            self.assertTrue(select(r,QUEUE)[0],part)

    def test_computed_and_ambiguous_receivers_remain_unknown(self):
        for panel in (SRC.replace("canvas.","layer.canvas."),SRC.replace("canvas.","find()."),
                      SRC.replace("    canvas.","    canvas = title\n    canvas.")):
            term = panel.splitlines()[-1].strip()
            r = page({PANEL:panel},PANEL,term,OPTIONS)
            self.assertEqual(result(r)["comparison"],"unknown")
            self.assertTrue(select(r,QUEUE)[0])
