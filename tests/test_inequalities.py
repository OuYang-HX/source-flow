from copy import deepcopy
import json
from unittest import TestCase

from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from tests.test_argument_relation import BOX, FACT, PATH, QUEUE, decide, fact, page


def collect(pair, forms, include=False, change=None):
    source, text, a, b = pair

    def records():
        if change:
            change()
        yield dict(file=PATH, ruleId="coordinates", text=text, range=dict(byteOffset=dict(start=a, end=b)))

    return review(None, {PATH: source.encode()}, records(), whole_match=True, facts=FACT,
                  include_values=include, contract=dict(BOX, model="linear", forms=forms))


class Inequalities(TestCase):
    def test_multiple_joint_margins(self):
        rows = [[1, -1, 0, 0], [-1, 0, 1, -1], [0, -2, 1, 0]]
        for a, b in [(-5, 4), (1, 4), (2, 2), (0, 0)]:
            f = fact(page("x+y, x, x+y+1", params="x,y"), minParameter=a, maxParameter=b,
                     model="linear", forms=rows)
            info = f["numeric"]
            self.assertEqual(info["margins"], [a, 0, 1+a-b])
            self.assertEqual(info["independent"], [2*a-b, 2*a-2*b, 2*a+1-2*b])
            self.assertEqual(f["tests"], [[n >= 0 for n in info["margins"]]])
            self.assertEqual(f["comparison"], "present" if min(info["margins"]) < 0 else "absent")

    def test_tuples_and_all_signed_margins(self):
        rows = [[-1, -1, 10], [1, 1, -10]]
        pair = page("x, y", params="x,y", calls="def pen(): paint(1,9)\ndef ink(): paint(3,7)\n")
        f = fact(pair, model="linear", forms=rows)
        self.assertEqual((f["tests"], f["independentTests"]), ([[True, True]]*2, [False, False]))
        self.assertFalse(select(collect(pair, rows), QUEUE)[0])
        one = fact(page("0-x"), model="linear", forms=[[-1, 0]])
        self.assertEqual(one["numeric"]["margins"], [0])
        many = fact(page("x,x,x,x,x,x,x,x"), model="linear", forms=[[32767]*9]*8)
        self.assertEqual(many["numeric"]["minimumMargin"], 32767)

    def test_nested_snapshot_and_redaction(self):
        forms = [[1, 1, -9321]]
        pair = page("x, 9321-x")
        payload = collect(pair, forms, change=lambda: forms[0].clear())
        self.assertFalse(select(payload, QUEUE)[0])
        self.assertNotIn("9321", json.dumps(payload))
        for include in (False, True):
            clean = collect(pair, [[1, 1, -9321]], include)
            self.assertFalse(select(clean, QUEUE)[0])
            self.assertNotIn(b"9321", context_json(clean))
            edits = [lambda f: f.update(dimensions=[2, True]), lambda f: f.update(independentTests=[]),
                     lambda f: f.update(axes=[]), lambda f: f.update(tests=[[False]]), lambda f: f.update(roots=[])]
            if include:
                edits += [lambda f: f["numeric"].update(margins=[-1]),
                          lambda f: f["numeric"].update(independent=[0]),
                          lambda f: f["numeric"].update(forms=[[]])]
            for change in edits:
                corrupt = deepcopy(clean)
                change(corrupt["items"][0]["after"]["facts"][FACT])
                self.assertTrue(select(corrupt, QUEUE)[0])

    def test_nested_example_isolation_and_budget(self):
        from jstring.capabilities import capabilities
        from jstring.argument_bounds import _Projection
        from jstring.decision_errors import Exhausted
        from jstring.inequalities import measure

        def rows():
            examples = capabilities(FACT)["reviewContracts"][FACT]["examples"]
            return next(item["forms"] for item in examples if item["model"] == "linear")

        original = deepcopy(rows())
        rows()[0].clear()
        self.assertEqual(rows(), original)
        projection = _Projection({}, [dict(kind="parameter")], (1, 5))
        projection.budget = 4
        with self.assertRaises(Exhausted):
            measure(projection, [0], [[1, 0]])

    def test_guards_and_schema(self):
        for forms in (None, [], [1], [[]], [[1]], [[0, 0]], [[1, 2], [2, 1, 1]], [[True, 0]],
                      [[2, 32768]], [[1]*10], [[1, 1]]*9, [["x", 2]], {"a": [1, 0]}):
            self.assertEqual(decide(page("x"), model="linear", forms=forms)["reason"], "invalid_input")
        for value in ("x, 1", "x*x", "x / 2", "32767+x"):
            self.assertEqual(decide(page(value), model="linear", forms=[[1, 1]])["reason"], "unsupported")
