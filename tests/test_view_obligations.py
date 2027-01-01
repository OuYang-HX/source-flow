from copy import deepcopy
from unittest import TestCase

from jstring import Inspector, Request
from jstring.handle_protocol import brief
from jstring.review_queue import select
from tests.test_handle_views import FILE, FACT, question, result
from tests.test_view_helpers import get, page

DECL = """def mark(k): pass
def erase(k): pass
"""
LIVE = dict(refresh="refresh", withdraw="erase")
PRIOR = dict(LIVE, mark="mark")


class ViewObligations(TestCase):
    def test_one_withdrawal_is_not_a_reset_and_lost_views_are_not_withdrawn(self):
        steps = ("x = issue(1); v = crop(x); a = v; w = crop(a); t = crop(x); erase(a); "
                 "v = w; w = t; v = t")
        _, f = result(steps, "live-views", DECL, **LIVE)
        self.assertEqual((f["liveViews"],f["pendingViews"]),([2,3],[2,3]))
        self.assertEqual(f["handles"][2],"lost")
        self.assertEqual(f["events"][f["witnessEvent"]]["handle"],2)
        self.assertEqual(brief(f)["pendingViews"],2)
        updated = page(steps+"; refresh(x)", "live-views", DECL, **LIVE)
        self.assertEqual(get(updated)["liveViews"],[])
        self.assertFalse(select(updated, "handle-state")[0])

    def test_last_mark_is_per_owner_and_a_new_view_can_survive(self):
        steps = "x = issue(1); y = issue(1); mark(x); v = crop(x); mark(y)"
        for suffix, expected in (("",[]),("; mark(x)",[2]),("; mark(x); erase(v)",[])):
            _, f = result(steps+suffix+"; w = crop(x)", "prior-views", DECL, **PRIOR)
            self.assertEqual(f["pendingViews"],expected)
            self.assertEqual(f["liveViews"][-1],3)
            self.assertEqual(f["events"][f["markEvent"]]["handle"],0)
            self.assertGreater(brief(f)["markLine"],1)

    def test_temporary_and_returned_views_in_reused_helper_summaries(self):
        helpers = DECL + """def roll(k):
    v = crop(k)
    erase(v)
    return crop(k)
"""
        steps = "x = issue(1); v = roll(x); mark(x); erase(v); w = roll(x)"
        report = page(steps, "prior-views", helpers, **PRIOR)
        f = get(report)
        self.assertEqual((f["liveViews"],f["summaries"]),([4],1))
        self.assertFalse(select(report,"handle-state")[0])
        _, live = result(steps.replace("; mark(x)", ""), "live-views", helpers, **LIVE)
        self.assertEqual(live["pendingViews"],[4])

    def test_invalid_prefixes_and_malformed_evidence_stay(self):
        for suffix in ("", "; mark(v)", "; mark(x); retire(x)", "; mark(x); erase(x)",
                       "; mark(x); erase(v); color(v)", "; mark(x); refresh(x); erase(v)",
                       "; mark(x); erase(v); w = crop(v)", "; mark(x); x = v"):
            r = page("x = issue(1); v = crop(x)"+suffix, "prior-views", DECL, **PRIOR)
            self.assertEqual(get(r)["comparison"],"unknown")
            self.assertTrue(select(r,"handle-state")[0])
        r = page("x = issue(1); mark(x); v = crop(x)", "prior-views", DECL,
                 branches="zero-tests", **PRIOR)
        self.assertFalse(select(r,"handle-state")[0])
        for update in (dict(liveViews=[True]),dict(liveViews=[]),dict(pendingViews=[1]),
                       dict(markEvent=False),dict(markEvent=1),dict(witnessEvent=0)):
            copy = deepcopy(r)
            get(copy)["paths"][0].update(update)
            self.assertTrue(select(copy,"handle-state")[0])

    def test_strict_markers(self):
        code,q = question("x = issue(1)", "prior-views", DECL, **PRIOR)
        for diff in (dict(withdraw="crop"),dict(mark="mark!"),dict(mark="refresh"),
                     dict(check="live-views"),dict(clear="wipe")):
            bad = Request(FILE,q.start,q.end,FACT,dict(q.contract,**diff))
            self.assertEqual(Inspector({FILE:code}).decide(bad).reason.value,"invalid_input")
