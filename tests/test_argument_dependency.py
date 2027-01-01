"""Entry slot tracing through selected direct arguments and internal review guards."""
from copy import deepcopy
import json
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select

PATH = "page.py"
FACT = "argument_dependency"
QUEUE = "argument-dependency"
OPTIONS = dict(entry="sketch", inputMask=1, outputMask=5)


def request(code, **options):
    a = code.encode().index(b"draw(")
    b = code.encode().index(b"\n", a)
    return Request(PATH, a, b, FACT, dict(OPTIONS, **options))


def ask(code, **options):
    return Inspector({PATH: code}).decide(request(code, **options)).to_dict()


def fact(code, **options):
    return ask(code, **options)["answer"]["facts"][FACT]


def review_page(code, **options):
    q = request(code, **options)
    raw = code.encode()
    start = raw.index(b"draw(")
    end = raw.index(b"\n", start)
    point = dict(file=PATH, ruleId="drawing", text=raw[start:end].decode(),
                 range=dict(byteOffset=dict(start=start, end=end)))
    return review(None, {PATH: raw}, [point], whole_match=True, facts=FACT, contract=q.contract)


PLAIN = """def sketch(x, y):
    t = y + 2
    draw(t, x, t + y)
"""
CHAIN = """def line(a, b):
    draw(b, a, 9)
def rotate(s, t):
    line(t, s)
def sketch(x, y):
    rotate(x, y)
def background():
    sketch(1, 2)
"""


class ArgumentDependency(TestCase):
    def test_masks_and_demand_driven_boundary(self):
        answer = fact(PLAIN)
        self.assertEqual(answer["comparison"], "absent", answer)
        self.assertEqual(answer["dependencies"], [2, 2])
        self.assertFalse(answer["indexUsed"])
        self.assertEqual(answer["openParameters"], 1)
        self.assertEqual(fact(PLAIN, outputMask=2)["dependencies"], [1])
        self.assertEqual(fact(PLAIN, outputMask=7, inputMask=2)["dependencies"], [2, 1, 2])
        self.assertEqual(fact(PLAIN.replace("t + y", "x - x"))["comparison"], "present")
        extra = PLAIN.replace("t, x, t", "t, ink(x), t")
        self.assertEqual(fact(extra)["dependencies"], [2, 2])
        self.assertEqual(fact(extra, outputMask=2)["comparison"], "unknown")

    def test_named_boundary_stops_before_literal_caller(self):
        result = fact(CHAIN)
        self.assertEqual(result["dependencies"], [1, 0], result)
        self.assertEqual(result["invocations"], 2)
        self.assertTrue(result["indexUsed"])
        self.assertEqual(fact(CHAIN, outputMask=2)["dependencies"], [2])
        self.assertEqual(fact(CHAIN, entry="rotate")["dependencies"], [1, 0])
        self.assertEqual(fact(CHAIN, entry="line")["dependencies"], [2, 0])
        self.assertEqual(fact(CHAIN, entry="line")["invocations"], 0)
        self.assertTrue(select(review_page(CHAIN), QUEUE)[0])
        self.assertFalse(select(review_page(CHAIN, outputMask=2), QUEUE)[0])

    def test_many_callers_and_reordered_actuals(self):
        code = """def line(a, b):
    draw(a, 0, b)
def sketch(x, y):
    line(x, y)
    line(y, x)
"""
        data = fact(code)
        self.assertEqual(data["dependencies"], [3, 3], data)
        self.assertEqual(data["invocations"], 2)
        missing = code + "def other(v):\n    line(v, v)\n"
        self.assertEqual(fact(missing)["comparison"], "unknown")

    def test_other_source_file_and_incremental_call_update(self):
        page = "def line(a, b):\n    draw(4, b, a)\n"
        scene = "from page import line as nextRow\ndef sketch(x, y): nextRow(y, x)\n"
        query = request(page, entryFile="scene.py")
        first = Inspector({PATH: page, "scene.py": scene})
        before = first.decide(query).to_dict()["answer"]["facts"][FACT]
        self.assertEqual(before["dependencies"], [0, 2], before)
        self.assertEqual(before["entry"]["file"], "scene.py")
        after = first.updated({PATH: page, "scene.py": scene.replace("y, x", "x, y")})
        self.assertEqual(after.decide(query).to_dict()["answer"]["facts"][FACT]["dependencies"], [0, 1])
        self.assertEqual(first.decide(query).to_dict()["answer"]["facts"][FACT], before)

    def test_exhaustion_never_becomes_absence(self):
        from jstring.callers import Callers
        for limits in (dict(max_edges=0), dict(max_work=0)):
            view = Inspector({PATH: CHAIN})
            service = view._ensure_callers()
            view._callers = Callers(service.ev, service.resolver, service.unit_for, **limits)
            d = view.decide(request(CHAIN)).to_dict()
            self.assertEqual(d["reason"], "exhausted", d)
            self.assertFalse(d["answer"]["facts"][FACT]["nodes"])

    def test_invalid_and_incomplete_inputs(self):
        for options in (dict(inputMask=False), dict(entry="a.b"), dict(inputMask=0),
                        dict(outputMask=256), dict(unknown=True)):
            self.assertEqual(ask(PLAIN, **options)["reason"], "invalid_input")
        for options in (dict(inputMask=4), dict(outputMask=8), dict(entry="absent"), dict(entryFile="absent.py")):
            self.assertEqual(fact(PLAIN, **options)["comparison"], "unknown")
            self.assertTrue(select(review_page(PLAIN, **options), QUEUE)[0])
        for changed in (PLAIN.replace("t, x,", "t if x else 4, x,"), PLAIN + PLAIN,
                        PLAIN.replace("t = y + 2", "t = opaque(y)")):
            self.assertEqual(fact(changed)["comparison"], "unknown")
        self.assertEqual(ask(PLAIN, entry="absent")["reason"], "unsupported")
        relation = Request(PATH, request(PLAIN).start, request(PLAIN).end, "argument_relation",
                           dict(model="index", minParameter=0, maxParameter=10))
        self.assertEqual(Inspector({PATH: PLAIN}).decide(relation).reason.value, "unsupported")
        # A caller is never inferred for an unresolved helper.
        self.assertEqual(fact(CHAIN.replace("rotate(x, y)", "brush(x, y)"))["comparison"], "unknown")

    def test_deferral_recomputes_leaf_masks_from_checked_sites(self):
        report = review_page(PLAIN)
        self.assertFalse(select(report, QUEUE)[0])
        brief = json.loads(context_json(report))["items"][0]["after"]["facts"][FACT]
        self.assertEqual(brief["dependencies"], [2, 2])
        self.assertNotIn("nodes", brief)
        self.assertNotIn("sketch", str(brief))
        for damage in (lambda f: f.update(dependencies=[0, 0]),
                       lambda f: f.update(inputMask=2),
                       lambda f: f.update(outputMask=3),
                       lambda f: f["roots"].reverse(),
                       lambda f: f["arguments"].reverse(),
                       lambda f: f["parameters"].reverse(),
                       lambda f: f["nodes"][0]["edges"][0].update(to=0),
                       lambda f: next(n for n in f["nodes"] if n["kind"] == "parameter").update(index=0),
                       lambda f: f["nodes"].pop()):
            edited = deepcopy(report)
            damage(edited["items"][0]["after"]["facts"][FACT])
            self.assertTrue(select(edited, QUEUE)[0])
