"""Routes ending at a call in a different procedure; no project code is run."""
from copy import deepcopy
import json
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from jstring.shape_schema import digest
from tests.test_review_contract import record


PATH, SITE, FACT = "brush.py", "emit(p)", "optional_value"
OPTIONS = dict(argument=0, provider="pick", callers="local")
PAINT = """def paint(p, q):
    if q is None:
        return
    emit(p)
"""
DRAW = """
def draw():
    a = pick()
    b = pick()
    paint(a,b)
"""


def decision(source, options=OPTIONS):
    start = source.index(SITE)
    req = Request(PATH, start, start+len(SITE), FACT, options)
    return Inspector({PATH:source}).decide(req).to_dict()


def fact(source, options=OPTIONS):
    return decision(source,options)["answer"]["facts"][FACT]


def compare(before, after):
    return review({PATH:before.encode()}, {PATH:after.encode()}, [record(PATH,after,SITE)],
                  before_records=[record(PATH,before,SITE)], whole_match=True, facts=FACT, contract=OPTIONS)


class OptionalCallers(TestCase):
    def test_open_formals_and_provider_bits(self):
        opts = dict(argument=0,provider="pick",inputs="optional")
        self.assertEqual(fact(PAINT,opts)["missingRows"],[2])
        src = PAINT.replace("    emit", "    p = pick()\n    emit")
        f = fact(src,opts)
        self.assertEqual(f["missingRows"], [2,3])
        self.assertEqual(f["reachedRows"], [2,3,6,7])
        self.assertEqual(f["selectedOrigins"], [2,2,2,2])
        self.assertEqual(decision(PAINT)["reason"], "unsupported")

    def test_same_procedure_can_be_called_with_different_bindings(self):
        src = PAINT + DRAW.replace("paint(a,b)", "paint(b,b)\n    paint(a,b)")
        f = fact(src)
        self.assertEqual(f["missingRows"],[6])
        self.assertEqual(f["reachedRows"],[2,3,6,7])
        self.assertEqual(f["selectedOrigins"],[1,1,2,2])
        report = compare(src.replace("paint(a,b)", "paint(a,a)"),src)
        item, = json.loads(context_json(report,queue="optional-value",explain_origins=True))["items"]
        info = item["after"]["facts"][FACT]
        self.assertEqual((info["routeCount"], info["witnessRoute"], info["inputRow"]), (2,1,2))
        trace = info["originPaths"]["paths"][0]
        self.assertEqual((trace["row"], trace["route"], trace["inputRow"]), (6,1,2))
        self.assertEqual([h["source"] for h in trace["hops"] if h["role"]=="provider"],[2])
        self.assertIn("formal", [h["role"] for h in trace["hops"]])

    def test_reverse_procedures_and_return_helpers_share_bits(self):
        source = PAINT + """def prefer(x,y):
    if x is not None:
        return x
    return y
def forward(x,y):
    chosen = prefer(x,y)
    paint(chosen, y)
def draw():
    a = pick()
    b = pick()
    forward(a,b)
"""
        f = fact(source,dict(OPTIONS,helpers="local"))
        self.assertEqual(f["selectedOrigins"], [1,0])
        self.assertEqual(f["comparison"], "absent")
        self.assertEqual(len(f["calls"]),1)
        self.assertEqual(len(f["callerPaths"][0]["calls"]),2)
        self.assertEqual(decision(source)["reason"], "unsupported")

    def test_missing_root_policy_or_transformation_keeps_the_whole_question(self):
        incoming = PAINT + "def draw(a,b):\n    paint(a,b)\n"
        self.assertEqual(decision(incoming)["reason"],"unsupported")
        self.assertEqual(fact(incoming,dict(OPTIONS,inputs="optional"))["missingRows"],[2])
        for extra in ("def extra():\n    paint(tint(),pick())\n", "def extra():\n    return paint\n",
                      "def extra():\n    paint(pick())\n", "def extra():\n    extra()\n    paint(pick(),pick())\n"):
            self.assertEqual(decision(PAINT+DRAW+extra)["reason"],"unsupported")
        for opt in (dict(helpers="snapshot"),dict(inputs=True),dict(callers="any")):
            self.assertEqual(decision(PAINT+DRAW,dict(OPTIONS,**opt))["reason"],"invalid_input")

    def test_caller_replay_rejects_changed_routes_or_positions(self):
        src = PAINT + DRAW.replace("paint(a,b)", "paint(b,b)")
        report = compare(src,src.replace("paint(b,b)", "paint(a,a)"))
        self.assertFalse(select(report,"optional-value")[0])
        for edit in (lambda f:f["routes"][0][1]["parameters"].reverse(),
                     lambda f:f["routes"].append(f["routes"][0]),
                     lambda f:f["callerPaths"].clear(),
                     lambda f:f["routes"][0][0]["program"][-1]["values"][1].update(slot=1),
                     lambda f:f.update(callers="snapshot")):
            bad = deepcopy(report)
            f = bad["items"][0]["after"]["facts"][FACT]
            edit(f)
            f["evidenceTag"] = digest({k:v for k,v in f.items() if k!="evidenceTag"})
            self.assertTrue(select(bad,"optional-value")[0])
