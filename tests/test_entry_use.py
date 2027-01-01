"""Whole Java drawing statements and calls under an explicit entry contract."""

from copy import deepcopy
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_queue import select
from tests.test_review_contract import record


FACT, QUEUE = "call_contexts", "call-contexts"
POINT = "new java.awt.Point()"
OPTIONS = dict(model="entry-use", entry="paint", ownerType="java.awt.Point",
               operation="new", receiver="exact")
MATH = dict(model="entry-use", entry="paint", ownerType="java.lang.Math", operation="abs")
CHAIN = """class Sketch {
    void paint() { this.layer(); }
    void layer() { dot(); }
    void dot() { new java.awt.Point(); }
}"""


def page(src, selected=POINT, options=OPTIONS, path="Sketch.java"):
    row = record(path, src, selected)
    return review(None, {path: src.encode()}, [row], whole_match=True, facts=FACT, contract=options)


def fact(report):
    return report["items"][0]["after"]["facts"][FACT]


class EntryUse(TestCase):
    def check(self, report, owner, operation, hops):
        f = fact(report)
        self.assertIs(f["ownerMatch"], owner)
        self.assertIs(f["operationMatch"], operation)
        self.assertIs(f["linked"], hops is not None)
        self.assertEqual(f["hops"], hops)
        present = owner and operation and hops is not None
        self.assertEqual(f["comparison"], "present" if present else "absent")
        self.assertEqual(bool(select(report, QUEUE)[0]), present)

    def unknown(self, report):
        self.assertEqual(fact(report)["comparison"], "unknown")
        self.assertTrue(select(report, QUEUE)[0])

    def test_exact_receiver_chain_and_both_selections(self):
        for selected in (POINT, POINT + ";"):
            self.check(page(CHAIN, selected), True, True, 2)

    def test_explicit_import_in_entry(self):
        src = "import java.awt.Point;\nclass Sketch { void paint() { new Point(); } }"
        self.check(page(src, "new Point();"), True, True, 0)

    def test_static_entry_and_implicit_java_lang(self):
        for call in ("java.lang.Math.abs(-1)", "Math.abs(-1)"):
            src = "class Sketch { static void paint(){ line(); } static void line(){ " + call + "; } }"
            self.check(page(src, call, MATH), True, True, 1)
            self.check(page(src, call, dict(MATH, operation="round")), True, False, 1)

    def test_disconnected_and_different_owner(self):
        detached = CHAIN.replace("this.layer();", "")
        self.check(page(detached), True, True, None)
        self.check(page(CHAIN, options=dict(OPTIONS, ownerType="java.awt.Rectangle")), False, True, 2)

    def test_ambiguous_names(self):
        src = "import java.awt.*;\nclass Sketch { void paint(){ new Point(); } }"
        self.unknown(page(src, "new Point()"))
        src = ("class Sketch { static void paint(){ Sketch Math = new Sketch(); Math.abs(-1); }"
               " int abs(int n){ return n; } }")
        self.unknown(page(src, "Math.abs(-1)", MATH))

    def test_unsupported_routes_and_selections(self):
        for src in (CHAIN.replace("class Sketch", "class Sketch extends Canvas"),
                    CHAIN.replace(POINT + ";", "Runnable later = () -> " + POINT + ";"),
                    CHAIN.replace("void layer()", "void layer(int n) {} void layer()")):
            with self.subTest(src=src):
                self.unknown(page(src))
        self.unknown(page(CHAIN, "java.awt.Point"))
        self.unknown(page("def paint():\n    Point()\n", "Point()", OPTIONS, "sketch.py"))

    def test_negative_evidence_must_remain_consistent(self):
        original = page(CHAIN, options=dict(OPTIONS, ownerType="java.awt.Rectangle"))
        self.assertFalse(select(original, QUEUE)[0])
        for change in (dict(ownerMatch=True), dict(operationMatch=False), dict(linked=False),
                       dict(hops=1), dict(frames=[]), dict(receiverSite={})):
            with self.subTest(change=change):
                altered = deepcopy(original)
                fact(altered).update(change)
                self.assertTrue(select(altered, QUEUE)[0])

    def test_invalid_contract_names(self):
        path = "Sketch.java"
        view = Inspector({path: CHAIN})
        start = CHAIN.encode().index(POINT.encode())
        for change in (dict(ownerType="Point"), dict(ownerType="java..Point"),
                       dict(entry="this.paint"), dict(operation="Math.abs"), dict(receiver="any")):
            req = Request(path, start, start + len(POINT), FACT, dict(OPTIONS, **change))
            self.assertEqual(view.decide(req).reason.value, "invalid_input")

    def test_cycle_absence_needs_all_parent_edges_closed(self):
        src = CHAIN.replace("this.layer();", "").replace(POINT + ";", POINT + "; layer();")
        answer = page(src)
        self.check(answer, True, True, None)
        frames = fact(answer)["frames"]
        self.assertEqual(len(frames), 2)
        for mutate in (lambda r: r[0].update(closed=False),
                       lambda r: r[0]["parents"][0].update(frame=True),
                       lambda r: r[1]["parents"][0].update(frame=2),
                       lambda r: r.pop()):
            altered = deepcopy(answer)
            mutate(fact(altered)["frames"])
            self.assertTrue(select(altered, QUEUE)[0])

    def test_entry_use_limits_and_source_scope(self):
        from jstring.callers import Callers
        path = "Sketch.java"
        start = CHAIN.index(POINT)
        for limits in (dict(max_depth=1),dict(max_work=1),dict(max_edges=1),dict(max_calls=0)):
            view = Inspector({path:CHAIN})
            old = view._ensure_callers()
            view._callers = Callers(old.ev,old.resolver,old.unit_for,**limits)
            r = view.decide(Request(path,start,start+len(POINT),FACT,OPTIONS))
            self.assertEqual(r.reason.value,"exhausted")
        for text in (CHAIN.replace("void dot()", "int java; void dot()"),
                     "import other.java; "+CHAIN,
                     CHAIN.replace(POINT,POINT+" {}")):
            self.unknown(page(text,POINT+" {}" if POINT+" {}" in text else POINT))

    def test_shared_caller_chooses_shortest_path(self):
        src = CHAIN.replace("this.layer();", "this.layer(); dot();")
        self.check(page(src),True,True,1)
