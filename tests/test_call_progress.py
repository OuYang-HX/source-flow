"""Boolean recursion, reachability, and negative queue certificates."""
from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from tests.test_review_contract import record

MODEL = dict(model="boolean")
FACT = "call_progress"
QUEUE = "call-progress"
FLAT = ("def fold(x: bool):\n    if x: fold(not x)\n"
        "def draw(x: bool):\n    fold(x)\n")
CYCLIC = FLAT.replace("not x","x")


def ask(source,call="fold(x)",file="Sheet.py"):
    offset = source.rindex(call)
    q = Request(file,offset,offset+len(call),FACT,MODEL)
    return Inspector({file:source}).decide(q).answer["facts"][FACT]


def page(source):
    return review(None,{"Sheet.py":source.encode()},[record("Sheet.py",source,"fold(x)")],
                  whole_match=True,facts=FACT,contract=MODEL)


class Progress(TestCase):
    def test_same_target_different_inputs(self):
        ok,bad = ask(FLAT),ask(CYCLIC)
        self.assertEqual((ok.get("returns"),ok.get("states")),([0,1],2),ok)
        self.assertEqual((bad["returns"],bad["cycles"]),([0],[1]))
        self.assertEqual(bad["loop"],[[1,1],[1,1]])
        self.assertFalse(select(page(FLAT),QUEUE)[0])
        self.assertTrue(select(page(CYCLIC),QUEUE)[0])
        example = context_json(page(CYCLIC),queue=QUEUE)
        self.assertIn(b'"example"',example)
        self.assertNotIn(b'"programs"',example)

    def test_mutual_calls_and_java_state_updates(self):
        src = ("class Sketch { static void turn(boolean b) { if (b) { fold(b); } }\n"
               "static void fold(boolean x) { boolean z = x; if (x) { z = !z; } turn(z); }\n"
               "static void draw(boolean x) { fold(x); } }")
        self.assertEqual(ask(src,file="Sketch.java")["comparison"],"absent")
        bad = ask(src.replace("!z","z"),file="Sketch.java")
        self.assertEqual(bad["cycles"],[1])
        self.assertEqual(len(bad["loop"]),3)

    def test_siblings_are_not_active_forever(self):
        src = FLAT.replace("if x: fold(not x)","if x:\n        fold(False)\n        fold(False)")
        self.assertEqual(ask(src)["returns"],[0,1])
        src = src.replace("fold(False)\ndef draw","fold(True)\ndef draw")
        self.assertEqual(ask(src)["cycles"],[1])

    def test_only_calls_on_demand(self):
        src = ("def fold(x: bool):\n    if x: absent()\n"
               "def draw(x: bool):\n    if x: return\n    fold(x)\n    unknown()\n")
        fact = ask(src)
        self.assertEqual((fact["returns"],fact["bypassed"]),([0],[1]))
        self.assertFalse(select(page(src),QUEUE)[0])
        self.assertEqual(ask(src.replace("if x: return","if not x: return"))["comparison"],"unknown")
        self.assertEqual(ask(CYCLIC.replace("    fold(x)","    fold(True)\n    fold(x)"))["comparison"],
                         "unknown")

    def test_rejects_unbound_non_boolean_indirect_or_unreachable(self):
        for src in (FLAT.replace("bool","int"),FLAT.replace("fold(not x)","absent(x)"),
                    FLAT.replace("fold(not x)","fold()"),FLAT.replace("fold(not x)","o.fold(x)"),
                    FLAT.replace("def fold","async def fold"),
                    FLAT.replace("    fold(x)","    if False: fold(x)"),
                    FLAT.replace("    fold(x)","    fold = x\n    fold(x)")):
            with self.subTest(src=src):
                self.assertEqual(ask(src)["comparison"],"unknown")
                self.assertTrue(select(page(src),QUEUE)[0])
        with patch("jstring.call_progress._DEPTH",0):
            self.assertEqual(ask(FLAT)["status"],"exhausted")

    def test_bad_tables_and_misplaced_observations_cannot_defer(self):
        good = page(FLAT)
        for edit in (lambda f:f.update(observation=True),lambda f:f.update(returns=[]),
                     lambda f:f["programs"][1]["calls"][0].update(rows=[-1,1]),
                     lambda f:f["programs"][0]["calls"][0].update(rows=[False,1]),
                     lambda f:f["programs"][1]["calls"][0].update(target=-1),
                     lambda f:f["programs"][1].update(declaration=f["site"]),
                     lambda f:f.update(states=1),lambda f:f.update(loop=[[1,1]])):
            bad = deepcopy(good)
            edit(bad["items"][0]["after"]["facts"][FACT])
            self.assertTrue(select(bad,QUEUE)[0])

    def test_exponential_dag_has_one_state_per_reachable_invocation(self):
        src = "def p0(x: bool):\n    return\n"
        for i in range(1,14):
            src += f"def p{i}(x: bool):\n"+f"    p{i-1}(x)\n"*2
        src += "def draw(x: bool):\n    p13(x)\n"
        f = ask(src,"p13(x)")
        self.assertEqual((f.get("comparison"),f.get("states")),("absent",28),f)

    def test_contract_is_explicit(self):
        for opts in ({},{"model":"likely"},{"model":"boolean","budget":2}):
            with self.assertRaises(ValueError):
                review(None,{"Sheet.py":FLAT.encode()},[record("Sheet.py",FLAT,"fold(x)")],
                       whole_match=True,facts=FACT,contract=opts)
