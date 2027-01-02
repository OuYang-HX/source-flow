"""A constant result can still have caller-side reachability requirements."""
from copy import deepcopy
from unittest import TestCase

from jstring import Inspector,Request
from jstring.review_queue import select
from jstring.shape_schema import digest
from jstring.text_links import tag
from tests.test_linked_flag_languages import OPTIONS
from tests.test_linked_word_languages import drawings
from tests.test_word_flags import BASE, BOARD, FACT, PANEL, QUEUE, SRC, draw, page, result


def via(code):
    source = "from panel import paint\n"+code+"\n"
    return page({BOARD:source,PANEL:SRC},PANEL,"canvas.emit(title)",dict(BASE,flags="booleans"))


def forward(path,source,impossible):
    call = "paint(right)"
    fixed = 'paint("ink")'
    if path.endswith(".py"):
        condition = 'right=="r"' + (' and right!="r"' if impossible else '')
        return source.replace(call,f'if {condition}:\n        route()')+f'def route():\n    {fixed}\n'
    if path.endswith(".java"):
        condition = 'right.equals("r")' + (' && !right.equals("r")' if impossible else '')
        return source.replace('View.'+call+';',f'if ({condition}) {{ route(); }}').replace(
            'class Board {',f'class Board {{ static void route() {{ View.{fixed}; }}')
    if path.endswith(".go"):
        condition = 'right=="r"' + (' && right!="r"' if impossible else '')
        return source.replace(call,f'if {condition} {{ route() }}')+f'func route() {{ {fixed} }}\n'
    condition = 'right==="r"' + (' && right!=="r"' if impossible else '')
    hint = "" if path.endswith(".js") else ": void"
    return source.replace(call+';',f'if ({condition}) {{ route(); }}')+f'\nfunction route(){hint} {{ {fixed}; }}'


class WordControlCalls(TestCase):
    def test_reachability_beyond_constant_hop(self):
        for files,board,panel,term in drawings():
            i = files[panel].encode().index(term.encode())
            for impossible in (True,False):
                with self.subTest(board=board,impossible=impossible):
                    code = forward(board,files[board],impossible)
                    request = Request(panel,i,i+len(term.encode()),FACT,OPTIONS)
                    f = Inspector({**files,board:code}).decide(request).answer["facts"][FACT]
                    if impossible:
                        self.assertEqual(f["comparison"],"unknown")
                        self.assertIn("no caller tuple reaches",str(f["reasons"]))
                    else:
                        self.assertEqual(f["comparison"],"absent",f.get("reasons"))
                        self.assertEqual((f["controlCalls"],f["dataMasks"],f["guardMasks"]),(1,[0],[1]))

    def test_control_caller_may_itself_receive_a_data_binding(self):
        prefix = 'def route(t):\n    paint("ink")\ndef draw(x):\n    if x:\n        route(x)\n'
        report = via(prefix+'def sketch(y):\n    draw(y)')
        f = result(report)
        self.assertEqual((f["invocations"],f["controlCalls"],f["booleanMask"]),(2,1,1))
        self.assertEqual(f["variableMasks"],[0])
        self.assertFalse(select(report,QUEUE)[0])
        report = via(prefix+'def sketch(y):\n    if not y:\n        draw(y)')
        self.assertEqual(result(report)["comparison"],"unknown")
        self.assertTrue(select(report,QUEUE)[0])

    def test_independent_caller_alternatives_and_empty_vectors(self):
        chain = 'def route():\n    paint("ink")\ndef draw():\n    route()\n'
        r = via(chain+'def a(x):\n    if x and not x:\n        draw()\ndef b(y):\n    if y:\n        draw()')
        f = result(r)
        self.assertEqual(f["controlCalls"],3)
        self.assertCountEqual(f["outcomes"],["unreachable","stable"])
        self.assertEqual(f["dataMasks"],[0,0])
        self.assertFalse(select(r,QUEUE)[0])

    def test_roles_are_consistent_by_source_declaration_across_invocations(self):
        panel = 'def paint(title,b):\n    if b:\n        canvas.emit(title)\n'
        for first in ("False","True"):
            r = draw(f'if y:\n    paint(x,{first})\nelse:\n    paint("ink",x)',"x,y",panel=panel)
            self.assertEqual(result(r)["comparison"],"unknown")
            self.assertTrue(select(r,QUEUE)[0])
        ok = draw('if y:\n    paint(x,True)\nelse:\n    paint("ink",False)',"x,y",panel=panel)
        self.assertEqual(result(ok)["booleanMask"],2)

    def test_replay_rejects_broken_parent_links(self):
        original = via('def route():\n    paint("ink")\ndef draw(x):\n    if x:\n        route()')
        self.assertFalse(select(original,QUEUE)[0])
        for edit in ("target","call","invocation","count","detached"):
            report = deepcopy(original)
            f = result(report)
            stage = next(s for s in f["guards"]["routes"] if "controlParents" in s)
            link = stage["controlParents"][0]
            if edit=="count":
                f["controlCalls"] = True
            elif edit=="detached":
                del stage["controlParents"]
            elif edit=="invocation":
                link["invocation"] = 0
            else:
                link[edit] = f["site"]
            f["identityTag"] = digest([f["proof"],f["guards"],f["roots"],f["policy"]])
            f["linkTag"] = tag(f)
            self.assertTrue(select(report,QUEUE)[0],edit)
