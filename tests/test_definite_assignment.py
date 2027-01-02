"""Input-correlated assignment evidence. No snippets are run."""
from copy import deepcopy
import json
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from jstring.shape_schema import digest
from tests.test_review_contract import record


FACT, QUEUE = "definite_assignment", "definite-assignment"
OPTIONS = dict(argument=0, inputs="zero", expect="written")
SRC = """def draw(x, y):
    if x == 0:
        shade = 7
    if x != 0:
        return
    emit(shade)
"""
OBS = "emit(shade)"


def ask(src, ext="py", observation=OBS, **options):
    path = "Canvas." + ext
    start = src.encode().index(observation.encode())
    req = Request(path, start, start+len(observation), FACT, dict(OPTIONS, **options))
    return Inspector({path:src}).decide(req).to_dict()


def fact(*args, **options):
    return ask(*args, **options)["answer"]["facts"][FACT]


def pair(other):
    file = "Canvas.py"
    return review({file:SRC.encode()}, {file:other.encode()}, [record(file,other,OBS)],
                  before_records=[record(file,SRC,OBS)], facts=FACT, contract=OPTIONS, whole_match=True)


class DefiniteAssignment(TestCase):
    def test_implicit_and_missing_have_distinct_states(self):
        for path, src, state in (
            ("js","function draw(){ let shade; emit(shade); }","js-undefined"),
            ("go","package p\nfunc draw(){var shade int; emit(shade)}","go-zero"),
            ("cpp","void draw(){int shade; emit(shade);}","cpp-uninitialized"),
            ("java","class Canvas { static void draw(){int shade; emit(shade);} }","java-unassigned"),
            ("rs","fn draw(){let shade:i32; emit(shade);}","rust-unassigned")):
            with self.subTest(lang=path):
                f = fact(src, path, expect="initialized")
                self.assertEqual(f["states"],[state])
                self.assertEqual(f["missingRows"],[] if path in ("go","js") else [0])

    def test_compound_predicates_and_last_writers(self):
        src = SRC.replace("x == 0", "x == 0 or y == 0").replace("x != 0","not (y == 0 or x == 0)")
        f = fact(src)
        self.assertEqual(f["reachedRows"], [0,1,2])
        self.assertFalse(f["missingRows"])
        f = fact(src.replace("    emit(shade)", "    if y != 0:\n        shade = 9\n    emit(shade)"))
        self.assertEqual(f["reachingWrites"], [0,0,1])

    def test_direct_boolean_switches_and_copies(self):
        src = """class Canvas { static void draw(boolean x,boolean y) {
            int shade;
            int initial = 1;
            if (x && !y) { shade = initial; }
            if (!x || y) { return; }
            emit(initial, shade);
        } }"""
        f = fact(src, "java", "emit(initial, shade)", inputs="booleans", argument=1)
        self.assertEqual(f["reachedRows"], [1])
        self.assertEqual(f["states"], ["assigned"])

    def test_pointer_address_and_null_writes(self):
        src = "void draw(int x){int t=0; int *shade; if(x==0){shade=&t;} else {shade=0;} emit(shade);}"
        f = fact(src, "c",expect="initialized")
        self.assertTrue(f["locals"][f["selectedSlot"]]["pointer"])
        self.assertEqual(f["states"],["assigned","assigned"])
        self.assertEqual(f["reachingWrites"], [2,3])
        self.assertEqual(fact(src.replace("else {shade=0;}",""),"c")["missingRows"],[1])

    def test_missing_or_mutable_input_cannot_explain_a_later_write(self):
        for ext, src in (
            ("py", SRC.replace("shade = 7", "x = 1\n        shade = 7")),
            ("py", SRC.replace("shade = 7", "shade = mix()")),
            ("js", "function draw(){let shade=shade; emit(shade);}"),
            ("java", "class Canvas{static void draw(){int a;int shade=a;emit(shade);}}"),
            ("cpp", "void draw(){int shade; int *ptr=&shade; *ptr=3;emit(shade);}"),
            ("rs", "fn draw(){let shade:i32; shade=1; shade=3; emit(shade);}"),
            ("go", "package p\nfunc draw(){var shade int; shade:=2; emit(shade)}")):
            self.assertEqual(ask(src,ext)["reason"],"unsupported")
        self.assertEqual(ask(SRC,expect="default")["reason"],"invalid_input")
        self.assertEqual(ask(SRC,argument=True)["reason"],"invalid_input")

    def test_replay_and_missing_witness(self):
        report = pair(SRC.replace("x != 0", "y != 0"))
        page = json.loads(context_json(report, queue=QUEUE, explain_origins=True))
        f = page["items"][0]["after"]["facts"][FACT]
        self.assertEqual(f["witnessRow"],1)
        self.assertEqual(f["originPaths"]["paths"][0]["state"],"python-unbound")
        base = pair(SRC.replace("shade = 7","shade = x"))
        self.assertFalse(select(base,QUEUE)[0])
        for edit in (lambda f:f["events"][0].update(guard=[]), lambda f:f["tests"][0].update(taken=0),
                     lambda f:f.update(missingCount=False), lambda f:f["reachingWrites"].clear(),
                     lambda f:f["locals"][0].update(pointer=True), lambda f:f["exits"].clear(),
                     lambda f:f["arguments"][0].update(slot=False)):
            bad = deepcopy(base)
            fact = bad["items"][0]["after"]["facts"][FACT]
            edit(fact)
            fact["evidenceTag"] = digest({k:v for k,v in fact.items() if k!="evidenceTag"})
            self.assertTrue(select(bad,QUEUE)[0])
