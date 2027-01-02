"""By-value helper projections and a helper-only PR."""
from copy import deepcopy
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from jstring.shape_schema import digest
from tests.test_review_contract import record


FACT, TARGET, PATH, QUEUE = "optional_value", "emit(a)", "art/draw.py", "optional-value"
LOCAL = dict(provider="pick", argument=0, helpers="local")
PAGE = """def draw():
    first = pick()
    spare = pick()
    a = prefer(first, spare)
    if spare is None:
        return
    emit(a)
"""
PREFER = """def prefer(x, y):
    if x is None:
        return y
    return x

"""


def ask(src, options=LOCAL):
    start = src.index(TARGET)
    req = Request(PATH, start, start + len(TARGET), FACT, options)
    return Inspector({PATH:src}).decide(req).to_dict()


def fact(src):
    return ask(src)["answer"]["facts"][FACT]


def changed(other):
    src = "from brush import prefer\n" + PAGE
    a = {PATH:src.encode(), "art/brush.py":PREFER.encode()}
    b = dict(a, **{"art/brush.py":other.encode()})
    return review(a, b, [], before_records=[record(PATH,src,TARGET)], whole_match=True,
                  after_changes=True, facts=FACT, contract=dict(LOCAL, helpers="snapshot"))


class OptionalHelpers(TestCase):
    def test_delta_re_solves_the_unchanged_call_and_exposes_positions(self):
        report = changed("def prefer(x, y):\n    return x\n")
        self.assertEqual(report["recordReuse"]["reusedRecords"], 1)
        item, = select(report,QUEUE)[0]
        before, after = (item[k]["facts"][FACT] for k in ("before", "after"))
        self.assertEqual(before["selectedOrigins"], [1,0])
        self.assertEqual(after["selectedOrigins"], [0,0])
        self.assertEqual((before["missingRows"],after["missingRows"]), ([],[2]))
        ctx = context_json(report,queue=QUEUE)
        self.assertIn(b'"targetFile":"art/brush.py"',ctx)
        self.assertNotIn(b"prefer",ctx)
        self.assertNotIn(b"spare",ctx)

    def test_repeated_call_sites_have_distinct_frames_and_sources(self):
        helper = "def obtain():\n    return pick()\n\n"
        f = fact(helper + PREFER + PAGE.replace("pick()", "obtain()"))
        self.assertEqual(f["providerSites"][0], f["providerSites"][1])
        self.assertEqual(f["reachedRows"], [2,3])
        self.assertEqual(f["selectedOrigins"], [1,0])
        self.assertEqual(len(f["calls"]), 3)
        self.assertNotEqual(f["calls"][0]["site"], f["calls"][1]["site"])

    def test_nested_arguments_and_local_reassignment(self):
        src = """def copy(x):
    original = x
    x = None
    return original

""" + PREFER + PAGE.replace("prefer(first, spare)", "copy(prefer(copy(first), copy(spare)))")
        ans = fact(src)
        self.assertEqual(ans["missingRows"], [])
        self.assertEqual(ans["selectedOrigins"], [1,0])
        self.assertEqual(len(ans["calls"]), 4)

    def test_all_unsupported_cases_remain_open(self):
        for helper in (PREFER.replace("return x","return prefer(x, y)"),
                       PREFER.replace("return y","return color(y)"),
                       PREFER.replace("    return x",""),
                       PREFER.replace("prefer(x, y)", "prefer(x, y, z)"),
                       PREFER.replace("return x","return"),
                       "def prefer(x, y):\n    return x\n" + PREFER):
            self.assertEqual(ask(helper+PAGE)["reason"], "unsupported")
        self.assertEqual(ask(PREFER+PAGE+"    prefer = spare\n")["reason"], "unsupported")
        self.assertEqual(ask(PREFER+PAGE,dict(provider="pick", argument=0))["reason"], "unsupported")
        self.assertEqual(ask(PREFER+PAGE,dict(LOCAL,helpers=True))["reason"], "invalid_input")

    def test_replay_requires_bound_sites_and_all_results(self):
        base = changed(PREFER.replace("x is None","None is x"))
        self.assertFalse(select(base,QUEUE)[0])
        for edit in (lambda call:call["parameters"].reverse(),
                     lambda call:call["arguments"].pop(),
                     lambda call:call.update(scope=call["site"]),
                     lambda call:call["body"][0]["yes"][0]["value"].update(slot=0),
                     lambda call:call["body"][-1].update(op="exit")):
            report = deepcopy(base)
            f = report["items"][0]["before"]["facts"][FACT]
            edit(f["program"][2]["value"])
            f["evidenceTag"] = digest({k:v for k,v in f.items() if k!="evidenceTag"})
            self.assertTrue(select(report,QUEUE)[0])
