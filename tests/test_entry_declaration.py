"""Declaration evidence at explicitly selected classroom drawing calls."""

from copy import deepcopy
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_queue import select
from tests.test_review_contract import record


PATH, FACT, QUEUE = "Sketch.java", "call_contexts", "call-contexts"
OPTIONS = dict(model="entry-declaration", entry="paint", modifier="native", receiver="exact")
STATIC = dict(model="entry-declaration", entry="paint", modifier="static")
POINT = "this.dot(2)"
SOURCE = """class Sketch {
    void paint() { this.layer(); }
    void layer() { trim(); }
    void trim() { this.dot(2); }
    private native void dot(int radius);
}"""


def request(src, point, opts):
    start = src.encode().index(point.encode())
    return Request(PATH, start, start + len(point.encode()), FACT, opts)


def page(src, point=POINT, opts=OPTIONS):
    return review(None, {PATH: src.encode()}, [record(PATH, src, point)],
                  whole_match=True, facts=FACT, contract=opts)


def fact(report):
    return report["items"][0]["after"]["facts"][FACT]


class EntryDeclaration(TestCase):
    def check(self, report, match, hops, modifiers, body):
        f = fact(report)
        self.assertIs(f["linked"], hops is not None)
        self.assertEqual(f["hops"], hops)
        self.assertIs(f["modifierMatch"], match)
        self.assertEqual(f["modifiers"], sorted(modifiers))
        self.assertIs(f["hasBody"], body)
        present = match and hops is not None
        self.assertEqual(f["comparison"], "present" if present else "absent")
        self.assertEqual(bool(select(report, QUEUE)[0]), present)

    def unknown(self, report):
        self.assertEqual(fact(report)["comparison"], "unknown")
        self.assertTrue(select(report, QUEUE)[0])

    def test_native_instance_through_implicit_and_this_calls(self):
        report = page(SOURCE)
        self.check(report, True, 2, ["private", "native"], False)
        self.assertEqual(fact(report)["declaration"]["line"], 5)
        self.assertIn("receiverSite", fact(report))

    def test_body_and_visibility_at_entry(self):
        src = ("class Sketch { void paint(){ stroke(3); } "
               "protected final synchronized void stroke(int width) {} }")
        modifiers = ["protected", "final", "synchronized"]
        for key in (*modifiers, "public", "native"):
            with self.subTest(key=key):
                self.check(page(src, "stroke(3)", dict(OPTIONS, modifier=key)),
                           key in modifiers, 0, modifiers, True)

    def test_static_target(self):
        src = ("class Sketch { static void paint(){ outline(); } "
               "static void outline(){ shade(1); } public static void shade(int tint) {} }")
        for key in ("public", "static", "private"):
            report = page(src, "shade(1)", dict(STATIC, modifier=key))
            self.check(report, key != "private", 1, ["public", "static"], True)
            self.assertNotIn("receiverSite", fact(report))

    def test_unlinked_matching_target(self):
        self.check(page(SOURCE.replace("this.layer();", "")), True, None, ["private", "native"], False)

    def test_wrong_arity_overload_and_missing_body(self):
        for declaration in ("private native void dot();",
                            "private native void dot(int radius); void dot() {}",
                            "private void dot(int radius);"):
            with self.subTest(declaration=declaration):
                self.unknown(page(SOURCE.replace("private native void dot(int radius);", declaration)))

    def test_other_receiver_and_wrong_dispatch(self):
        src = SOURCE.replace("this.dot(2);", "Sketch brush = this; brush.dot(2);")
        self.unknown(page(src, "brush.dot(2)"))
        self.unknown(page(SOURCE.replace("private native", "private static native")))

    def test_cached_queries_keep_modifier_and_snapshot_separate(self):
        view = Inspector({PATH: SOURCE})
        reqs = [request(SOURCE, POINT, dict(OPTIONS, modifier=key))
                for key in ("native", "public", "private", "native")]
        updated = view.updated({PATH: SOURCE.replace("private native", "public final")
                               .replace("radius);", "radius) {}")})
        for snapshot, expected in ((view, [True, False, True, True]),
                                   (updated, [False, True, False, False]),
                                   (view, [True, False, True, True])):
            answers = snapshot.decide_many(reqs)
            self.assertEqual([item.answer["facts"][FACT]["modifierMatch"] for item in answers], expected)

    def test_modified_negative_evidence_stays_queued(self):
        original = page(SOURCE, opts=dict(OPTIONS, modifier="public"))
        self.assertFalse(select(original, QUEUE)[0])
        for change in (dict(modifierMatch=True), dict(modifiers=["public"]), dict(hasBody=True),
                       dict(declaration={}), dict(receiverSite={}), dict(frames=[]),
                       dict(linked=False), dict(hops=1)):
            with self.subTest(change=change):
                report = deepcopy(original)
                fact(report).update(change)
                self.assertTrue(select(report, QUEUE)[0])

    def test_unsupported_modifier_and_opaque_report(self):
        for change in (dict(modifier="abstract"),dict(modifier=["private"]),dict(receiver="any")):
            decision = Inspector({PATH:SOURCE}).decide(request(SOURCE,POINT,dict(OPTIONS,**change)))
            self.assertEqual(decision.reason.value,"invalid_input")
        altered = page(SOURCE,opts=dict(OPTIONS,modifier="public"))
        fact(altered)["detail"] = object()
        self.assertTrue(select(altered,QUEUE)[0])

    def test_operation_and_declaration_can_share_only_the_route(self):
        src = SOURCE.replace("this.dot(2);","new java.awt.Point(); this.dot(2);")
        op = dict(model="entry-use",entry="paint",receiver="exact",
                  ownerType="java.awt.Point",operation="new")
        calls = [request(src,POINT,OPTIONS),request(src,"new java.awt.Point()",op)]
        batch = Inspector({PATH:src}).decide_many(calls)
        rows = [d.answer["facts"][FACT] for d in batch]
        self.assertEqual([r["model"] for r in rows],["entry-declaration","entry-use"])
        self.assertEqual(rows[0]["hops"],rows[1]["hops"])
        rows[0]["frames"][0]["parents"].clear()
        self.assertEqual(len(rows[1]["frames"][0]["parents"]),1)
