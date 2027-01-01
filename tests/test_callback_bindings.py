"""Whole-call classroom brush registrations, including skipped observations."""
from copy import deepcopy
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from jstring.shape_schema import digest
from tests.test_review_contract import record

FILE, FACT, QUEUE = "brush.py", "call_contexts", "call-contexts"
OPTIONS = dict(model="shared-callback", register="listen", branches="zero-tests")
POINT = "listen(3187, blue)"
HEAD = """def blue(v): pass
def amber(v): pass
def relay(channel):
    listen(channel, blue)
def paint(p, q):
"""
SOURCE = HEAD + """    if p == 0:
        return
    listen(3187, blue)
    if q == 0:
        relay(7214)
"""


def page(src):
    return review(None, {FILE: src.encode()}, [record(FILE, src, POINT)],
                  whole_match=True, facts=FACT, contract=OPTIONS)


def fact(report):
    return report["items"][0]["after"]["facts"][FACT]


class CallbackBindings(TestCase):
    def test_registration_before_or_after_and_privacy(self):
        earlier = HEAD + "    if p == 0:\n        listen(7214, blue)\n    " + POINT + "\n"
        for src, reached, matching in ((SOURCE, [2, 3], [2]), (earlier, [0, 1, 2, 3], [0, 1])):
            report = page(src)
            f = fact(report)
            self.assertEqual((f["comparison"], f["reached"], f["matching"]), ("present", reached, matching))
            self.assertTrue(select(report, QUEUE)[0])
            text = context_json(report, queue=QUEUE)
            for token in (b"3187", b"7214", b"blue", b"relay"):
                self.assertNotIn(token, text)
        path = next(p for p in fact(page(SOURCE))["paths"] if 2 in p["rows"])
        a, b = path["events"]
        self.assertEqual(a["callback"], b["callback"])
        self.assertNotEqual(a["channel"], b["channel"])
        self.assertEqual([len(a["sites"]), len(b["sites"])], [1, 2])

    def test_same_channel_other_brush_and_disjoint_paths(self):
        skipped = SOURCE.replace("        return", "        listen(7214, blue)\n        return")
        for src in (SOURCE.replace("7214", "3187"), SOURCE.replace("channel, blue", "channel, amber"),
                    skipped.replace("relay(7214)", "listen(7214, amber)")):
            report = page(src)
            f = fact(report)
            self.assertEqual((f["comparison"], f["reached"], f["matching"]), ("absent", [2, 3], []))
            self.assertFalse(select(report, QUEUE)[0])

    def test_replay_rejects_inconsistent_evidence(self):
        original = page(SOURCE.replace("7214", "3187"))
        for edit in (lambda f, p: f.update(reached=[2]), lambda f, p: f.update(matching=[2]),
                     lambda f, p: p.update(rows=[]), lambda f, p: p["events"][0].update(channel=False),
                     lambda f, p: p["events"][1].update(callback={}),
                     lambda f, p: p["events"][0]["sites"].clear()):
            report = deepcopy(original)
            f = fact(report)
            edit(f, next(p for p in f["paths"] if 2 in p["rows"]))
            f["evidenceTag"] = digest({k: v for k, v in f.items() if k != "evidenceTag"})
            self.assertTrue(select(report, QUEUE)[0])

    def test_uncertain_calls_and_input_budget(self):
        for old, new in (("listen(channel, blue)", "relay(channel)"), ("relay(7214)", "dab(7214)"),
                         ("paint(p, q)", "paint(p, q, blue)"), ("paint(p, q)", "paint(p, q, listen)")):
            report = page(SOURCE.replace(old, new))
            self.assertEqual(fact(report)["comparison"], "unknown")
            self.assertTrue(select(report, QUEUE)[0])
        many = page(SOURCE.replace("paint(p, q)", "paint(p, q, r, s, t)"))
        self.assertEqual(fact(many)["status"], "exhausted")
        self.assertTrue(select(many, QUEUE)[0])

    def test_selection_and_contract(self):
        view = Inspector({FILE: SOURCE})

        def reason(point, **changes):
            start = SOURCE.encode().rindex(point.encode())
            req = Request(FILE, start, start + len(point.encode()), FACT, dict(OPTIONS, **changes))
            return view.decide(req).reason.value

        for point in ("relay(7214)", "listen(channel, blue)"):
            self.assertEqual(reason(point), "unsupported")
        for changes in (dict(register=""), dict(branches="all"), dict(other="amber")):
            self.assertEqual(reason(POINT, **changes), "invalid_input")

    def test_unreachable_binding_and_wrong_qualifier(self):
        shadow = SOURCE.replace("        return","        return\n        blue = amber")
        self.assertEqual(fact(page(shadow))["comparison"],"unknown")
        text = "class Art { static void blue(int v) {} static void run() { listen(6, Other::blue); } }"
        start = text.index("listen")
        q = Request("Art.java",start,text.index(";"),FACT,OPTIONS)
        self.assertEqual(Inspector({"Art.java":text}).decide(q).reason.value,"unsupported")

    def test_budget_and_infeasible_observation(self):
        for body,status in (("    if p == 0:\n        if p != 0:\n            "+POINT+"\n","unsupported"),
                            ("    "+POINT+"\n"+"    relay(2)\n"*48,"exhausted")):
            report = page(HEAD+body)
            self.assertEqual(fact(report)["status"],status)
            self.assertNotIn("paths",fact(report))
            self.assertTrue(select(report,QUEUE)[0])
