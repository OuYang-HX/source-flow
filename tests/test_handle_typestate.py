from copy import deepcopy
from dataclasses import replace
import json
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from tests.test_handle_protocol import FILE, OPTIONS, source
from tests.test_review_contract import record


FACT, QUEUE = "handle_state", "handle-state"
TABLE = dict(OPTIONS, model="typestate", allowed=2, otherAcquire="chalk",
             transitions={"rinse":[0, 0, 0], "dip":[1, 2, 2]})
HELPERS = """def chalk(v): return v
def rinse(v): pass
def dip(v): pass
def ready(a, b):
    t = b
    rinse(a)
    dip(t)
    return t
"""
GOOD = source("x = newpen(9321); y = chalk(4); z = ready(y,x); draw(x)", HELPERS)


def request(text, name="draw(x)", **opts):
    start = text.encode().rindex(name.encode())
    return Request(FILE, start, start+len(name), FACT, dict(TABLE, **opts))


def solve(src, **opts):
    return Inspector({FILE:src}).decide(request(src, **opts)).to_dict()


def page(src=GOOD):
    point = record(FILE, src, "draw(x)")
    return review(None, {FILE:src.encode()}, [point], whole_match=True, facts=FACT, contract=deepcopy(TABLE))


class StateTable(TestCase):
    def test_order_and_aliased_helper_arguments(self):
        for steps, current in (("x = newpen(4); a = x; dip(a)", 1),
                               ("x = chalk(4); dip(x)", 2),
                               ("x = newpen(5); t = ready(x,x)", 1),
                               ("x = newpen(6); a = x; x = newpen(6); dip(a)", 0),
                               ("x = chalk(2); y = newpen(4); rinse(y)", 1)):
            reply = solve(source(steps+"; draw(x)", HELPERS))
            self.assertEqual(reply["reason"], "solved", reply)
            f = reply["answer"]["facts"][FACT]
            self.assertEqual(f["selectedState"], current)
            self.assertEqual(f["history"][-1], [f["witnessEvent"], current])
            self.assertEqual(f["comparison"], "absent" if current == 1 else "present")
        g = solve(GOOD)["answer"]["facts"][FACT]
        self.assertEqual(g["machine"]["transitions"], [[1, 2, 2], [0, 0, 0]])
        self.assertEqual(g["events"][g["witnessEvent"]]["operation"], 0)
        self.assertEqual(len(g["events"][g["witnessEvent"]]["sites"]), 2)

    def test_rebind_costs_and_earlier_observation(self):
        text = source("x = newpen(1); draw(x); dip(x); draw(x)", HELPERS)
        q = request(text)
        first = text.index("draw(x)")
        other = dict(TABLE, transitions={"dip":[0, 1, 2], "rinse":[0, 0, 0]})
        batch = [q, replace(q, start=first, end=first+7), replace(q, contract=other),
                 replace(q, contract=dict(TABLE, allowed=0)), q]
        v = Inspector({FILE:text})
        decisions = v.decide_many(batch)
        self.assertEqual([r.to_dict() for r in decisions], [v.decide(r).to_dict() for r in batch])
        self.assertEqual([r.answer["facts"][FACT]["comparison"] for r in decisions],
                         ["absent", "present", "present", "present", "absent"])
        decisions[0].answer["facts"][FACT]["history"].clear()
        decisions[0].answer["facts"][FACT]["machine"]["transitions"][0][0] = 99
        self.assertEqual(decisions[-1].to_dict(), v.decide(q).to_dict())

    def test_reject_unknown_roles_and_malformed_tables(self):
        invalid = [dict(allowed=True), dict(allowed=8), dict(allowed=-1), dict(use="dip")]
        invalid.extend(dict(transitions=t) for t in (None, {}, {"dip":[0]}, {"dip":[True, 0]}, {"dip":(0, 1)},
            {"drop":[1, 2]}, {"dip":[0, 1], "rinse":[0, 0, 0]}, {"not a name":[0, 0]}, {"x":[0]*9},
            {f"f{i}":[0, 0] for i in range(9)}))
        for opts in invalid:
            self.assertEqual(solve(GOOD, **opts)["reason"], "invalid_input")
        for steps in ("x = newpen(1); rub(x)", "x = newpen(1); rub(x); dip(x)", "x = newpen(1); mix(x)"):
            self.assertEqual(solve(source(steps+"; draw(x)", HELPERS))["reason"], "unsupported")

    def test_negative_must_replay_and_preserve_privacy(self):
        p = page()
        self.assertFalse(select(p, QUEUE)[0])
        for token in ("9321", "newpen", "rinse", '"dip"', "chalk"):
            self.assertNotIn(token, json.dumps(p))
        for action in (lambda f: f.pop("history"), lambda f: f.update(selectedState=True),
                       lambda f: f["machine"].update(allowed=1),
                       lambda f: f["machine"]["transitions"][0].pop(),
                       lambda f: f["events"][f["witnessEvent"]].update(operation=True),
                       lambda f: f["events"][f["witnessEvent"]].update(operation=1),
                       lambda f: f["history"][-1].__setitem__(1, True)):
            bad = deepcopy(p)
            action(bad["items"][0]["after"]["facts"][FACT])
            self.assertTrue(select(bad, QUEUE)[0])
        pending = page(GOOD.replace("ready(y,x)", "ready(x,y)"))
        self.assertEqual(json.loads(context_json(pending, queue=QUEUE))["queue"]["selected"], 1)

    def test_nested_contract_is_snapshotted(self):
        options = deepcopy(TABLE)

        def points():
            options["transitions"]["dip"][0] = 2
            yield record(FILE, GOOD, "draw(x)")

        p = review(None, {FILE:GOOD.encode()}, points(), whole_match=True, facts=FACT, contract=options)
        self.assertFalse(select(p, QUEUE)[0])
