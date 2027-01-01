from copy import deepcopy
from unittest import TestCase

from jstring.review import review
from jstring.review_queue import select
from tests.test_review_contract import record
from tests.test_handle_views import FILE, FACT, question, result

PICK = """def choose(a, b):
    t = crop(b)
    return t
"""
NEST = PICK + """def inset(a, b):
    t = choose(b,a)
    return crop(t)
"""


def page(steps, check="owner-ended", helpers=NEST, **opts):
    code,q = question(steps,check,helpers,**opts)
    terminal = code.encode()[q.start:q.end].decode()
    return review(None,{FILE:code.encode()},[record(FILE,code,terminal)],
                  contract=q.contract,facts=FACT,whole_match=True)


def get(report):
    return report["items"][0]["after"]["facts"][FACT]


class Frames(TestCase):
    def test_fresh_per_invocation_and_nested_return_selection(self):
        steps = "a = issue(2); b = issue(2); y = inset(b,a); x = inset(a,b); retire(b)"
        report = page(steps)
        fact = get(report)
        self.assertEqual(fact["viewPath"],[0,4,5])
        self.assertEqual(fact["summaries"],2)
        self.assertEqual([(e["parent"],len(e["sites"])) for e in fact["events"]
                          if e["role"]=="derive"],[(1,3),(2,2),(0,3),(4,2)])
        self.assertFalse(select(report,"handle-state")[0])
        observed = page(steps.replace("retire(b)","retire(a)"))
        self.assertEqual(get(observed)["comparison"],"present")
        self.assertTrue(select(observed,"handle-state")[0])

    def test_temporary_view_can_be_used_before_return(self):
        helper = PICK + """def touch(a):
    t = choose(a,a)
    color(t)
    return a
"""
        report = page("a = issue(4); x = touch(a); wipe(x)", "release-marked", helper,clear="wipe")
        self.assertFalse(select(report,"handle-state")[0])
        observed = page("a = issue(4); x = touch(a)", "release-marked", helper,clear="wipe")
        self.assertEqual(get(observed)["comparison"],"present")

    def test_event_order_and_symbolic_locals(self):
        helper = PICK + """def series(a, b):
    t = choose(a,b)
    refresh(b)
    v = choose(b,a)
    refresh(a)
    return v
"""
        _, f = result("a = issue(1); b = issue(2); x = series(a,b)","expired-view",
                       helper, refresh="refresh")
        self.assertEqual(f["viewPath"],[0,3])
        self.assertTrue(f["expired"])
        self.assertEqual(f["viewVersion"],0)
        self.assertEqual(f["ownerVersion"],1)
        state, _ = result("a = issue(1); b = issue(2); x = series(a,b)","expired-view",
                          helper.replace("return v","return crop(v)"),refresh="refresh")
        self.assertEqual(state,"unsupported")

    def test_temporary_cannot_be_claimed_by_another_call(self):
        report = page("a = issue(1); y = inset(a,a); x = inset(a,a)")
        self.assertFalse(select(report,"handle-state")[0])
        for parent in (1,4,False):
            changed = deepcopy(report)
            last = [e for e in get(changed)["events"] if e["role"]=="derive"][-1]
            last["parent"] = parent
            self.assertTrue(select(changed,"handle-state")[0])

    def test_no_evidence_after_overflow_or_recursive_projection(self):
        many = "a = issue(2); "+"; ".join(f"y{i} = inset(a,a)" for i in range(16))+"; x = a"
        for steps,helper,reason in ((many,NEST,"exhausted"),
               ("a = issue(2); x = cycle(a)","def cycle(p): return cycle(p)\n","unsupported")):
            state, f = result(steps,helpers=helper)
            self.assertEqual((state,f["complete"],f["events"]),(reason,False,[]))
