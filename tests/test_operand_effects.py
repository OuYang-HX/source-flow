from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review_queue import select
from tests.test_argument_dependency import FACT, PATH, QUEUE, ask, fact, request, review_page


OPTS = dict(outputMask=1, writes="local", storage="fields")
PAIR = """def sketch(x, y, z):
    first = {"t": x}
    other = {"t": z}
    copy = first
    relay(copy, first, x, y)
    draw(first["t"])
def relay(a, b, s, t):
    stamp(b, a, t, s)
def stamp(left, right, paint, paper):
    right["t"] = paper
    left["t"] = paint
"""


class HelperWrites(TestCase):
    def test_substitute_before_committing_effects(self):
        f = fact(PAIR, **OPTS)
        self.assertEqual((f["comparison"], f["dependencies"], f["writeCount"]), ("absent", [2], 1))
        self.assertEqual(len(f["nodes"][0]["valueWrites"][0]["path"]), 2)
        different = PAIR.replace("relay(copy, first,", "relay(copy, other,")
        self.assertEqual(fact(different, **OPTS)["dependencies"], [1])
        cleared = PAIR.replace("    draw", '    copy["t"] = z\n    draw')
        self.assertEqual(fact(cleared, **OPTS)["writeCount"], 0)
        self.assertEqual(fact(cleared, **OPTS)["dependencies"], [4])
        self.assertEqual(fact(PAIR, outputMask=1, storage="fields")["comparison"], "unknown")

    def test_joins_remember_which_definition_was_a_call(self):
        text = PAIR.replace("    draw", '    if z:\n        first["t"] = z\n    draw')
        options = dict(OPTS, conditions="definitions")
        f = fact(text, **options)
        self.assertEqual(f["dependencies"], [6])
        self.assertEqual([bool(w) for w in f["nodes"][0]["valueWrites"]], [False, True])
        self.assertFalse(select(review_page(text, **options), QUEUE)[0])

    def test_damaged_paths_remain_in_queue(self):
        page = review_page(PAIR, **OPTS)
        self.assertFalse(select(page, QUEUE)[0])
        for damage in (lambda f,w: f.update(writeCount=False), lambda f,w: w.pop("input"),
                       lambda f,w: w["path"].reverse(), lambda f,w: w["path"].pop(),
                       lambda f,w: w.update(store=w["input"]),
                       lambda f,w: f["nodes"][0].pop("valueWrites")):
            out = deepcopy(page)
            f = out["items"][0]["after"]["facts"][FACT]
            damage(f, f["nodes"][0]["valueWrites"][0])
            self.assertTrue(select(out, QUEUE)[0])

    def test_ambiguous_or_hidden_effects(self):
        body = 'left["t"] = paint'
        for value in ("left[paint] = paper", 'left["t"] = right', 'left["t"] = other(paint)',
                      'left["t"] += paint', "other(left)", "relay(left, right, paint, paper)",
                      'if paint: left["t"] = paint', 'return left'):
            self.assertEqual(fact(PAIR.replace(body, value), **OPTS)["comparison"], "unknown", value)
        self.assertEqual(ask(PAIR, writes="local")["reason"], "invalid_input")
        self.assertEqual(ask(PAIR, storage="fields", writes=True)["reason"], "invalid_input")
        self.assertEqual(fact(PAIR.replace("def relay", "async def relay"), **OPTS)["comparison"], "unknown")

    def test_nested_static_records_and_contract_separation(self):
        text = """class Draw { static class Pad { int ink; }
        static void mark(Pad a, int v){a.ink=v;}
        static int sketch(int x, int y){Pad a=new Pad();mark(a,y);return a.ink;} }"""
        start = text.index("return")
        q = Request("Draw.java", start, text.index(";",start)+1, FACT,
                    dict(OPTS, entry="sketch", selection="return", inputMask=1))
        base = dict(q.contract)
        del base["writes"]
        def read(src):
            pos = src.index("return")
            point = replace(q, start=pos, end=src.index(";", pos)+1)
            return [r.to_dict()["answer"]["facts"][FACT]["comparison"]
                    for r in Inspector({q.file:src}).decide_many([point, replace(point, contract=base), point])]
        self.assertEqual(read(text), ["absent", "unknown", "absent"])
        self.assertEqual(read(text.replace("static class", "class")), ["unknown"] * 3)

    def test_output_policy_and_multilevel_depth(self):
        from tests.test_argument_policy import report
        page = report(PAIR, storage="fields", writes="local", allow=[2])
        self.assertFalse(select(page, "argument-policy")[0])
        pending = report(PAIR, storage="fields", writes="local", allow=[1])
        self.assertTrue(select(pending, "argument-policy")[0])
        src = "def sketch(x,y):\n    a=[x]\n    fill7(a,y)\n    fill1(a,y)\n    draw(a[0])\n"
        src += "".join(f"def fill{i}(p,t): fill{i+1}(p,t)\n" for i in range(1, 7))
        src += "def fill7(p,t): p[0]=t\n"
        self.assertEqual(ask(src, **dict(OPTS, storage="indexed"))["reason"], "exhausted")

    def test_reused_plan_does_not_share_evidence(self):
        q = request(PAIR, **OPTS)
        compiled = Inspector({PATH: PAIR})
        a, b = [out.answer["facts"][FACT] for out in compiled.decide_many([q, q])]
        self.assertEqual(a, b)
        self.assertIsNot(a["nodes"][0]["valueWrites"], b["nodes"][0]["valueWrites"])
