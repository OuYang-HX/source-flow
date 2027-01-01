"""Trace the exception occurrence leaving a selected classroom drawing call."""

from copy import deepcopy
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_queue import select
from jstring.shape_schema import digest
from tests.test_review_contract import record


FACT, QUEUE = "call_contexts", "call-contexts"
OPTIONS = dict(model="exception-escape", branches="zero-tests")
POINT = "stroke(p, q)"
REPEATED = """def stroke(p, q):
    raise ValueError()

def paint(p, q):
    try:
        stroke(p, q)
    except ValueError:
        stroke(p, q)
"""


def page(path, source, point=POINT, start=None):
    row = record(path, source, point, start=start)
    return review(None, {path: source.encode()}, [row], whole_match=True,
                  facts=FACT, contract=OPTIONS)


def fact(report):
    return report["items"][0]["after"]["facts"][FACT]


class ExceptionCalls(TestCase):
    def check(self, report, matching):
        f = fact(report)
        self.assertEqual(f["status"], "solved", f.get("reasons"))
        self.assertEqual(f["comparison"], "present" if matching else "absent")
        self.assertEqual(f["matching"], matching)
        self.assertEqual(bool(select(report, QUEUE)[0]), bool(matching))
        return f

    def test_python_skip_and_swapped_arguments(self):
        src = """def tint(a, b):
    if a != 0:
        raise ValueError()

def stroke(p, q):
    tint(q, p)

def paint(p, q):
    if p == 0:
        return
    try:
        stroke(p, q)
    except ValueError:
        raise
"""
        f = self.check(page("panel.py", src), [3])
        self.assertEqual(f["reached"], [2, 3])
        self.assertEqual(f["propagated"], [3])
        self.assertEqual(f["exceptional"], [3])

    def test_js_rethrow_and_fresh_error_of_same_type(self):
        src = """function stroke(p, q) { throw new Error(); }
function paint(p, q) {
    try { stroke(p, q); } catch (ink) { throw ink; }
}
"""
        self.check(page("panel.js", src), [0, 1, 2, 3])
        f = self.check(page("panel.js", src.replace("throw ink", "throw new Error()")), [])
        self.assertEqual(f["propagated"], [0, 1, 2, 3])
        self.assertEqual(f["exceptional"], [0, 1, 2, 3])

    def test_java_nested_cleanup_returns_or_replaces(self):
        src = """class Panel {
    static void stroke(int p, int q) { throw new IllegalArgumentException(); }
    static void paint(int p, int q) {
        try {
            try { stroke(p, q); }
            finally { if (p == 0) { return; } }
        } finally {
            if (q != 0) { throw new IllegalArgumentException(); }
        }
    }
}
"""
        f = self.check(page("Panel.java", src), [2])
        self.assertEqual(f["propagated"], [0, 1, 2, 3])
        self.assertEqual(f["exceptional"], [1, 2, 3])

    def test_cpp_rethrow_and_new_equal_integer(self):
        src = """void stroke(int p, int q) { throw 1; }
void paint(int p, int q) {
    try { stroke(p, q); } catch (...) { throw; }
}
"""
        self.check(page("panel.cpp", src), [0, 1, 2, 3])
        self.check(page("panel.cpp", src.replace("throw;", "throw 1;")), [])

    def test_identical_arguments_do_not_identify_the_throw(self):
        first = REPEATED.index(POINT, REPEATED.index("try:"))
        f = self.check(page("panel.py", REPEATED, start=first), [])
        self.assertEqual(f["propagated"], f["exceptional"])
        self.assertEqual(f["exceptional"], [0, 1, 2, 3])
        self.check(page("panel.py", REPEATED), [0, 1, 2, 3])

    def test_unresolved_and_recursive_helpers_remain_queued(self):
        for body in ("smudge(p, q)", "stroke(p, q)"):
            with self.subTest(body=body):
                src = REPEATED.replace("raise ValueError()", body)
                report = page("panel.py", src)
                self.assertEqual(fact(report)["comparison"], "unknown")
                self.assertTrue(select(report, QUEUE)[0])

    def test_replay_checks_frames_and_origin_even_with_new_digest(self):
        first = REPEATED.index(POINT, REPEATED.index("try:"))
        original = page("panel.py", REPEATED, start=first)
        self.check(original, [])
        for change in ("missing", "self", "origin"):
            with self.subTest(change=change):
                report = deepcopy(original)
                f = fact(report)
                index = f["roots"][0]
                root = f["frames"][index]
                if change == "missing":
                    del f["frames"]
                elif change == "self":
                    root["actions"][0]["child"] = index
                else:
                    # Substitute the caught call's ordinal for the escaping one.
                    self.assertNotEqual(root["result"][0], 0)
                    root["result"][0] = 0
                f["evidenceTag"] = digest({k: v for k, v in f.items() if k != "evidenceTag"})
                self.assertTrue(select(report, QUEUE)[0])

    def test_batch_keeps_site_results_and_mutable_evidence_separate(self):
        path = "panel.py"
        first = REPEATED.index(POINT, REPEATED.index("try:"))
        last = REPEATED.rindex(POINT)
        requests = [Request(path, pos, pos + len(POINT), FACT, OPTIONS)
                    for pos in (last, first, last)]
        inspector = Inspector({path: REPEATED})
        baseline = [inspector.decide(req).to_dict() for req in requests]
        replies = inspector.decide_many(requests)
        self.assertEqual([r.to_dict() for r in replies], baseline)
        facts = [r.answer["facts"][FACT] for r in replies]
        self.assertEqual([f["comparison"] for f in facts], ["present", "absent", "present"])
        facts[0]["frames"][facts[0]["roots"][0]]["actions"].clear()
        for other in facts[1:]:
            self.assertTrue(other["frames"][other["roots"][0]]["actions"])
        self.assertEqual([r.to_dict() for r in inspector.decide_many(requests)], baseline)

    def test_same_byte_closing_nested_python_suites(self):
        src = """def stroke(p, q):
    raise ValueError()
def paint(p, q):
    try:
        stroke(p, q)
    finally:
        try:
            pass
        finally:
            return
"""
        self.check(page("panel.py", src), [])

    def test_invalid_arity_literal_and_indirect_effects(self):
        for change in ("stroke(p)", "stroke(80000, q)", "box.stroke(p, q)"):
            text = REPEATED.replace("        "+POINT, "        "+change)
            report = page("paint.py", text, change)
            self.assertEqual(fact(report)["comparison"], "unknown")
            self.assertTrue(select(report, QUEUE)[0])
