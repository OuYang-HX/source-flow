"""All examples are inert strings. Only their syntax and query reports are inspected."""
from copy import deepcopy
from textwrap import dedent
import unittest

from evaluation.quality import exception_routes as oracle
from jstring import Inspector
from jstring.exception_routes import describe
from jstring.structure import enclosing


def _query(view, file, source, site, *, last=False):
    raw, needle = source.encode(), site.encode()
    start = raw.rindex(needle) if last else raw.index(needle)
    node = view.evaluator.exact_node(file, start, start + len(needle))
    return describe(view._ensure_flow(), file, node, view._unit(enclosing(node), view.evaluator.language_of(file)))


def _python(body, site="raise ValueError()"):
    code = dedent(body)
    return _query(Inspector({"canvas.py": code}), "canvas.py", code, site)


def _java(body, site="throw new IllegalArgumentException();", extra=None):
    code = "class Canvas {static void render(){" + body + "}}"
    return _query(Inspector({"Canvas.java": code, **(extra or {})}), "Canvas.java", code, site)


class TestExceptionRoutes(unittest.TestCase):
    def unknown(self, answer):
        self.assertIs(answer["complete"], False)
        self.assertTrue(answer["reasons"])
        self.assertEqual(answer["completion"], "unknown")
        self.assertEqual(answer["steps"], [])
        for key in ("selectedStep", "selectedException", "outgoingException", "selectedEscapes",
                    "exitsExceptionally"):
            self.assertIsNone(answer[key])

    def test_frozen_protocol(self):
        report = oracle.measure()
        self.assertEqual(report["counts"]["java"]["grades"], dict(exact=62, protected=10))
        self.assertEqual(report["counts"]["python"]["grades"], dict(exact=65, protected=12))
        self.assertEqual(report["historyGrades"], dict(exact=6, protected=2))
        self.assertEqual((report["equivalent"], report["unchanged"]), (6, 8))

    def test_scorer_rejects_partial_or_incorrect_evidence(self):
        row = oracle.inventory()["rows"][0]
        answer = oracle._query(Inspector({row["file"]: row["source"]}), row, False)
        self.assertEqual(oracle.classify(row, answer), "exact")
        for key, value, grade in (("steps", [], "wrong-steps"), ("byteOffset", {}, "misaligned"),
                                  ("complete", False, "invalid-unknown"), ("assumptions", [], "invalid")):
            self.assertEqual(oracle.classify(row, {**answer, key: value}), grade)

    def test_object_identity_across_cleanups(self):
        code = dedent("""
            def draw():
                try:
                    raise ValueError()
                except ValueError as first:
                    try:
                        raise ValueError()
                    finally:
                        raise first
        """)
        view = Inspector({"view.py": code})
        initial = _query(view, "view.py", code, "raise ValueError()")
        later = _query(view, "view.py", code, "raise ValueError()", last=True)
        selected = _query(view, "view.py", code, "raise first")
        self.assertTrue(initial["selectedEscapes"])
        self.assertFalse(later["selectedEscapes"])
        self.assertTrue(later["exitsExceptionally"])
        self.assertEqual(selected["selectedException"], initial["selectedException"])
        self.assertNotEqual(selected["selectedException"], later["selectedException"])
        self.assertEqual(selected["steps"][-2]["effect"], "override")
        self.assertEqual(selected["steps"][-1]["kind"], "rethrow")
        self.assertEqual(len(view._ensure_flow()._exception_route_cache.results), 1)

    def test_returned_exception_is_a_normal_value(self):
        fact = _python("""
            def draw():
                try: raise ValueError()
                except ValueError as item: return item
        """)
        self.assertEqual(fact["completion"], "return")
        self.assertFalse(fact["selectedEscapes"])
        self.assertFalse(fact["exitsExceptionally"])
        self.assertIsNone(fact["outgoingException"])
        self.assertEqual(fact["steps"][1]["effect"], "handle")

    def test_bare_rethrow_resumes_outer_active_exception(self):
        body = """
            def draw():
                try: raise ValueError()
                except Exception as ink:
                    try: raise IndexError()
                    except LookupError as ink: pass
                    raise
        """
        answer = _python(body)
        self.assertTrue(answer["selectedEscapes"])
        self.assertEqual(answer["outgoingException"]["type"], "builtins.ValueError")
        # The inner handler deleted its alias. It did not restore the old value.
        self.unknown(_python(body.rstrip() + " ink"))
        self.unknown(_python("def f():\n    raise\n", "raise"))

    def test_only_matching_requires_evaluating_a_handler_expression(self):
        self.unknown(_python("""
            def draw():
                try: raise ValueError()
                except (ValueError, PaintFailure): pass
        """))
        fact = _python("""
            def draw():
                try: raise ValueError()
                except Exception: pass
                except PaintFailure: pass
        """)
        self.assertEqual(fact["completion"], "fallthrough")
        self.assertIn("standard Python builtins", fact["assumptions"])

    def test_shadowed_and_version_dependent_names(self):
        for src in ("def f[ValueError]():\n    raise ValueError()\n",
                    "def f():\n    try: raise ValueError()\n    except IndexError, ValueError: pass\n",
                    "def f(ＶalueError):\n    raise ValueError()\n",
                    "def f():\n    raise ValueError()\nValueError = TypeError\n"):
            with self.subTest(src=src):
                view = Inspector({"layout.py": src})
                if view.evaluator.root_of("layout.py") is not None:
                    self.unknown(_query(view, "layout.py", src, "raise ValueError()"))

    def test_java_explicit_type_and_masked_name(self):
        shadow = {"Other.java": "class IllegalArgumentException extends RuntimeException {}"}
        self.unknown(_java("throw new IllegalArgumentException();", extra=shadow))
        site = 'throw new java.lang.IllegalArgumentException("size");'
        result = _java("try {" + site + "} catch (java.lang.RuntimeException e){return;}", site, shadow)
        self.assertEqual(result["completion"], "return")
        self.assertEqual(result["selectedException"]["type"], "java.lang.IllegalArgumentException")
        self.unknown(_java("throw new IllegalArgumentException();", extra={"Other.java": "class Broken {"}))

    def test_java_outer_catch_and_suppressed_rethrow(self):
        answer = _java("""try {
            try { throw new IllegalArgumentException(); }
            catch(IllegalArgumentException initial) { throw initial; }
            finally { int width=2; width=4; }
        } catch (RuntimeException paint) {
            try { throw paint; } finally { return; }
        }""")
        self.assertEqual([e["kind"] for e in answer["steps"]],
                         ["throw", "handler", "rethrow", "finally", "write", "write",
                          "handler", "rethrow", "finally", "return"])
        self.assertEqual(answer["steps"][-2]["effect"], "suppress")
        self.assertFalse(answer["exitsExceptionally"])

    def test_unproved_completion_and_dead_selection(self):
        self.unknown(_python("""
            def draw():
                try: raise ValueError()
                finally: return 1 / 0
        """))
        self.unknown(_java("if(false){throw new IllegalArgumentException();}"))
        self.unknown(_python("def f():\n    raise ValueError()\n", "ValueError()"))
        self.unknown(_python("""
            def draw():
                try: raise ValueError()
                finally: label = paint()
        """))

    def test_evidence_limit_and_depth(self):
        body = "def draw():\n" + "    shade = 0\n" * 95 + "    raise ValueError()\n"
        self.assertEqual(len(_python(body)["steps"]), 96)
        self.unknown(_python(body.replace("    raise", "    shade = 1\n    raise")))
        self.unknown(_java("try {" * 17 + "throw new IllegalArgumentException();" + "} finally {}" * 17))

    def test_cache_is_detached_and_bounded(self):
        code = "".join(f"def shade{i}():\n    raise ValueError({i})\n" for i in range(68))
        view = Inspector({"view.py": code})
        for i in range(68):
            result = _query(view, "view.py", code, f"raise ValueError({i})")
            self.assertTrue(result["selectedEscapes"])
        cache = view._ensure_flow()._exception_route_cache
        self.assertLessEqual(len(cache.results), 64)
        self.assertLessEqual(cache.weight, 2048)
        saved = deepcopy(result)
        result["steps"][0]["site"].clear()
        result["selectedException"].clear()
        self.assertEqual(_query(view, "view.py", code, "raise ValueError(67)"), saved)
