from copy import deepcopy
import json
from unittest import TestCase

from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from tests.test_handle_protocol import FILE, OPTIONS, MARKERS, answer, fact
from tests.test_review_contract import record

DRAWING = MARKERS + """def paint(turn):
    x = newpen(1273)
    y = x
    if turn == 0:
        x = newpen(4937)
    else:
        x = newpen(1768)
    rub(x)
    draw(y)
"""
QUERY = dict(OPTIONS, model="peak-cost", maximum=4000, branches="zero-tests")
QUEUE = "handle-state"


def cost_report(limit, full=False):
    return review(None, {FILE:DRAWING.encode()}, [record(FILE, DRAWING, "draw(y)")],
                  whole_match=True, facts="handle_state", contract=dict(QUERY, maximum=limit),
                  include_values=full)


def result(report):
    return report["items"][0]["after"]["facts"]["handle_state"]


class BranchDisposition(TestCase):
    def test_concurrent_local_numbers_keep_separate_ledgers(self):
        raw = result(cost_report(4000, True))
        self.assertEqual(raw["disallowed"], [0])
        self.assertEqual([(p["peak"], p["current"]) for p in raw["paths"]], [(6210,1273),(3041,1273)])
        report = cost_report(4000)
        self.assertTrue(select(report, QUEUE)[0])
        page = context_json(report, queue=QUEUE)
        self.assertIn(b"witnessRow", page)
        public = result(report)
        self.assertTrue(public["amountsHidden"])
        for value in (4937,1768,1273,6210,3041,4000):
            self.assertNotIn(str(value), json.dumps(report))
            self.assertNotIn(str(value).encode(), page)
        self.assertEqual([[e["overBudget"] for e in p["events"] if e["role"]=="acquire"]
                          for p in public["paths"]], [[False, True],[False, False]])

    def test_replay_rejects_missing_rows_wrong_mode_or_exposed_amounts(self):
        sample = cost_report(6210)
        self.assertFalse(select(sample, QUEUE)[0])
        self.assertFalse(select(cost_report(6210, True), QUEUE)[0])
        for corrupt in (lambda p: p.update(model="released-use"),
                        lambda p: p.update(amountsHidden=False),
                        lambda p: p.update(paths=[]),
                        lambda p: p.update(rows=[]),
                        lambda p: p["events"][0].update(overBudget=True),
                        lambda p: p["events"][0].update(units=1273)):
            report = deepcopy(sample)
            corrupt(result(report)["paths"][1])
            self.assertTrue(select(report, QUEUE)[0])

    def test_last_observation_only_and_no_partial_answers(self):
        opts = dict(point="draw(y)", model="outstanding-end", branches="zero-tests")
        self.assertEqual(fact(DRAWING, **opts)["disallowed"], [0,1])
        for src in (DRAWING+"    rub(y)\n", DRAWING.replace("x = newpen(1768)", "x = unexpected(y)")):
            f = fact(src, **opts)
            self.assertFalse(f["complete"])
            self.assertNotIn("paths", f)
        for wrong in ("random", 1, True, None):
            self.assertEqual(answer(DRAWING, point="draw(y)", branches=wrong)["reason"],"invalid_input")

    def test_release_through_helper_and_rebind(self):
        src = MARKERS + """def wash(t): rub(t)
def paint(side):
    x = newpen(7)
    y = x
    if side == 0:
        wash(y)
    if side != 0:
        y = newpen(7)
    rub(x)
"""
        f = fact(src, point="rub(x)", model="double-release", branches="zero-tests")
        self.assertEqual(f["disallowed"], [0])
        first, second = f["paths"]
        self.assertEqual(len(first["events"][first["previousRelease"]]["sites"]), 2)
        self.assertIsNone(second["previousRelease"])
