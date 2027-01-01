"""Explicit exits of inert brush drawings. The acquisition is the selected call."""
from copy import deepcopy
from unittest import TestCase

from jstring.review import review
from jstring.review_queue import select
from jstring.shape_schema import digest
from tests.test_handle_exits import FACT, OPTIONS, QUEUE, fact
from tests.test_review_contract import record


def inspect(path, source, explicit=True):
    options = dict(OPTIONS, exits="explicit") if explicit else OPTIONS
    return review(None, {path: source.encode()}, [record(path, source, "issue(1)")],
                  whole_match=True, facts=FACT, contract=options)


BRUSH = """def paint(p):
    brush = issue(1)
    tip = brush
    try:
        if p == 0:
            return
        raise ValueError()
    finally:
        retire(tip)
"""

PANEL = """class Panel {
    static void paint() {
        int ink = issue(1);
        int wash = ink;
        try {
            try { throw new IllegalArgumentException(); }
            finally { color(wash); }
        } catch (RuntimeException stroke) { retire(wash); }
    }
}
"""


class HandleUnwind(TestCase):
    def check(self, path, source, matching):
        report = inspect(path, source)
        f = fact(report)
        self.assertEqual(f["status"], "solved", f.get("reasons"))
        self.assertEqual(f["matching"], matching)
        self.assertEqual(bool(select(report, QUEUE)[0]), bool(matching))
        for part in f["paths"]:
            for jump in part["jumps"]:
                point = jump["site"]["byteOffset"]
                self.assertTrue(0 <= point["start"] < point["end"] <= len(source.encode()))
        return f

    def route(self, f, row, termination, kinds):
        path, = [part for part in f["paths"] if row in part["rows"]]
        self.assertEqual(path["termination"], termination)
        self.assertEqual([jump["kind"] for jump in path["jumps"]], kinds.split())

    def test_skip_acquisition_and_return_with_open_brush(self):
        src = """def paint(p, q):
    if p == 0:
        return
    x = issue(1)
    if q != 0:
        return
    retire(x)
"""
        f = self.check("brush.py", src, [3])
        self.assertEqual(f["reached"], [2, 3])
        self.route(f, 0, "return", "return")
        self.route(f, 2, "fallthrough", "")
        self.route(f, 3, "return", "return")

    def test_cleanup_resumes_both_pending_exits(self):
        f = self.check("brush.py", BRUSH, [])
        self.route(f, 0, "return", "return finally end")
        self.route(f, 1, "throw", "throw finally end")
        self.check("brush.py", BRUSH.replace("retire(tip)", "color(tip)"), [0, 1])

    def test_return_from_cleanup_replaces_throw(self):
        src = """def paint():
    ink = issue(1)
    try:
        raise ValueError()
    finally:
        return
"""
        f = self.check("brush.py", src, [0])
        self.assertEqual(f["paths"][0]["termination"], "return")
        self.assertEqual([j["kind"] for j in f["paths"][0]["jumps"]][:3],
                         ["throw", "finally", "return"])

    def test_nested_java_cleanup_precedes_parent_handler(self):
        f = self.check("Panel.java", PANEL, [])
        self.route(f, 0, "fallthrough", "throw finally end catch")
        escaped = PANEL.replace("RuntimeException", "NullPointerException")
        self.route(self.check("Panel.java", escaped, [0]), 0, "throw", "throw finally end")

    def test_python_parent_handler(self):
        src = """def paint():
    x = issue(1)
    try:
        raise ValueError()
    except Exception:
        retire(x)
"""
        self.route(self.check("brush.py", src, []), 0, "fallthrough", "throw catch")

    def test_outer_handler_sees_replacement_exception(self):
        src = """def paint():
    ink = issue(1)
    try:
        try:
            raise ValueError()
        finally:
            raise TypeError()
    except TypeError:
        retire(ink)
"""
        f = self.check("brush.py", src, [])
        self.assertEqual(f["paths"][0]["termination"], "fallthrough")
        missed = src.replace("except TypeError", "except ValueError")
        self.assertEqual(self.check("brush.py", missed, [0])["paths"][0]["termination"], "throw")

    def test_new_throw_in_finally_replaces_return(self):
        src = """function paint() {
    let x = issue(1);
    try { return; } finally { throw new Error(); }
}"""
        f = self.check("brush.js", src, [0])
        self.assertEqual(f["paths"][0]["termination"], "throw")
        self.assertEqual([j["kind"] for j in f["paths"][0]["jumps"]][:3],
                         ["return", "finally", "throw"])

    def test_numeric_throw_and_alias_handler(self):
        for path, header, kind, handler in (
            ("brush.js", "function paint()", "let", "catch (stroke)"),
            ("brush.cpp", "void paint()", "int", "catch (...)"),
        ):
            with self.subTest(path=path):
                prefix = f"{header} {{ {kind} x = issue(1); {kind} tip = x; "
                src = prefix + "try { throw 1; } " + handler + " { retire(tip); } }"
                self.route(self.check(path, src, []), 0, "fallthrough", "throw catch")
                self.route(self.check(path, prefix + "throw 1; }", [0]), 0, "throw", "throw")

    def test_unknown_exception_and_opt_in_boundary(self):
        for path, src, enabled in (
            ("brush.py", BRUSH.replace("ValueError", "UnseenInk"), True),
            ("Panel.java", PANEL.replace("IllegalArgumentException", "UnseenInk"), True),
            ("brush.py", BRUSH, False),
        ):
            with self.subTest(path=path, explicit=enabled):
                report = inspect(path, src, enabled)
                self.assertEqual(fact(report)["status"], "unsupported")
                self.assertTrue(select(report, QUEUE)[0])

    def test_retagged_jump_order_and_endpoint(self):
        original = inspect("Panel.java", PANEL)
        self.assertFalse(select(original, QUEUE)[0])
        for edit in (lambda p: p["jumps"].reverse(),
                     lambda p: p["jumps"].pop(2),
                     lambda p: p.update(termination="throw"),
                     lambda p: p.update(exit=p["jumps"][0]["site"])):
            changed = deepcopy(original)
            f = fact(changed)
            edit(f["paths"][0])
            f["evidenceTag"] = digest({k: v for k, v in f.items() if k != "evidenceTag"})
            self.assertTrue(select(changed, QUEUE)[0])

    def test_rethrow_skips_siblings_and_executes_inner_cleanup(self):
        src = """def draw():
    x = issue(1)
    try:
        try:
            raise ValueError()
        except ValueError:
            raise
        except Exception:
            color(x)
        finally:
            color(x)
    except Exception:
        retire(x)
"""
        self.route(self.check("brush.py", src, []), 0, "fallthrough",
                   "throw catch throw finally end catch")
        self.route(self.check("brush.py", src.replace("except Exception:\n        retire",
                                                     "except TypeError:\n        retire"), [0]),
                   0, "throw", "throw catch throw finally end")

    def test_shadowed_operations_and_constructor(self):
        for path, src in [
            ("brush.py", """def draw():
    x = issue(1)
    try:
        color(x)
    except ValueError as retire:
        return
    retire(x)
"""),
            ("brush.js", """function draw(Error){
                let x = issue(1);
                try { throw new Error(); } catch (ignored) { retire(x); }
            }"""),
            ("brush.ts", """function draw(): void {
                let x = issue(1);
                try { throw new Error(); } catch (x) { retire(x); }
            }"""),
            ("brush.cpp", """void draw() {
                int x = issue(1);
                try { throw 1; } catch (int x) { retire(x); }
            }""")]:
            with self.subTest(path=path):
                self.assertEqual(fact(inspect(path, src))["comparison"], "unknown")

    def test_exit_without_a_known_protected_region_is_not_invented(self):
        original = inspect("brush.py", BRUSH)
        for k, v in (("tests", False), ("events", 0)):
            report = deepcopy(original)
            f = fact(report)
            f["paths"][0]["jumps"][-1][k] = v
            f["evidenceTag"] = digest({k: v for k, v in f.items() if k != "evidenceTag"})
            self.assertTrue(select(report, QUEUE)[0])

    def test_cleanup_at_the_tail_of_cleanup(self):
        src = """def paint():
    x = issue(1)
    try:
        raise ValueError()
    finally:
        try:
            color(x)
        finally:
            retire(x)
"""
        f = self.check("brush.py", src, [])
        self.route(f, 0, "throw", "throw finally finally end end")
