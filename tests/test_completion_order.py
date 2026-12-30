"""Neutral source snippets are read as inert strings and never evaluated."""
from copy import deepcopy
from dataclasses import replace
import json
from textwrap import dedent
import unittest

from evaluation.quality import completion_order as oracle
from jstring import Inspector
from jstring.completion_order import CompletionContract, describe
from jstring.structure import enclosing


def _prepare(file, source, *markers, view=None):
    view = view or Inspector({file: source})
    data = source.encode()
    sites = []
    for marker in markers:
        needle = marker.encode()
        start = data.index(needle)
        sites.append(view.evaluator.exact_node(file, start, start + len(needle)))
    trigger, *rest = sites
    unit = view._unit(enclosing(trigger), view.evaluator.language_of(file))
    return (view._ensure_flow(), file, trigger, unit), CompletionContract(file, trigger, tuple(rest))


def _query(file, source, *markers, view=None):
    args, contract = _prepare(file, source, *markers, view=view)
    return describe(*args, contract=contract)


def _python(body, *markers):
    return _query("layout.py", dedent(body), *(markers or ("a = 1", "b = 2")))


def _java(body, *markers):
    code = "class Layout {static void draw(boolean wide) {" + body + "}}"
    return _query("Layout.java", code, *(markers or ("int a=1;", "int b=2;")))


class TestCompletionOrder(unittest.TestCase):
    def unknown(self, fact):
        self.assertIs(fact["complete"], False)
        self.assertTrue(fact["reasons"])
        self.assertEqual(fact["status"], "unknown")
        self.assertEqual(fact["exits"], {})
        for key in ("anchors", "executions", "witnesses", "assumptions"):
            self.assertEqual(fact[key], [])
        for key in ("entered", "skipped", "inputCount"):
            self.assertIsNone(fact[key])

    def test_frozen_and_edit_tracks(self):
        report = oracle.measure()
        self.assertEqual(report["counts"]["java"]["grades"], dict(exact=38, protected=5))
        self.assertEqual(report["counts"]["python"]["grades"], dict(exact=41, protected=8))
        self.assertEqual(report["historyGrades"], dict(exact=6, protected=2))
        self.assertEqual((report["equivalent"], report["unchanged"]), (6, 8))

    def test_scoring_is_evidence_sensitive(self):
        row = oracle.inventory()["rows"][0]
        answer = oracle._query(Inspector({row["file"]: row["source"]}), row, False)
        self.assertEqual(oracle.classify(row, answer), "exact")
        for key, value in (("executions", []), ("exits", {}), ("witnesses", []), ("anchors", []),
                           ("entered", True), ("complete", False), ("byteOffset", {})):
            self.assertNotEqual(oracle.classify(row, {**answer, key: value}), "exact")

    def test_conditioned_domain_and_prefix(self):
        answer = _python("""
            def draw(wide, dark):
                if not wide: return
                b = 2
                a = 1
                try:
                    if dark: raise ValueError()
                finally:
                    c = 3
        """, "a = 1", "c = 3", "b = 2")
        self.assertEqual(answer["status"], "none")
        self.assertEqual((answer["entered"], answer["skipped"]), (2, 2))
        self.assertEqual(answer["exits"]["return"], dict(status="unreachable", total=0, ordered=0))
        self.assertEqual([row["events"] for row in answer["executions"]], [[2, 0, 1], [2, 0, 1]])
        self.assertEqual([row["matched"] for row in answer["executions"]], [1, 1])
        never = _python("""
            def draw(wide):
                if wide and not wide: a = 1
                b = 2
        """)
        self.assertEqual(never["status"], "unreachable")
        self.assertEqual(never["witnesses"], [])

    def test_conditional_return_and_replaced_exception(self):
        answer = _java("""
            try {
                int a=1;
                if (wide) throw new ArithmeticException();
                return;
            } finally {
                if (wide) throw new ArithmeticException();
                int b=2;
            }
        """)
        self.assertEqual(answer["status"], "mixed")
        self.assertEqual(answer["exits"]["throw"]["status"], "none")
        self.assertEqual(answer["exits"]["return"]["status"], "all")
        steps = answer["witnesses"][1]["steps"]
        cleanup = next(s for s in steps if s["kind"] == "finally")
        self.assertEqual(cleanup["effect"], "override")
        self.assertNotEqual(cleanup["pendingException"], answer["executions"][1]["outgoingException"])
        self.assertEqual(steps[-1]["exception"], answer["executions"][1]["outgoingException"])

    def test_nested_dispatch_and_suppression(self):
        answer = _python("""
            def draw(wide):
                a = 1
                try:
                    try:
                        raise IndexError()
                    except LookupError:
                        try: raise ValueError()
                        except ValueError: pass
                        raise
                    except Exception:
                        return
                finally:
                    if wide: return
                    b = 2
        """)
        thrown, returned = answer["executions"]
        self.assertEqual(thrown["outgoingException"]["type"], "builtins.IndexError")
        self.assertEqual(returned["completion"], "return")
        self.assertIsNone(returned["outgoingException"])
        path = answer["witnesses"][1]["steps"]
        self.assertEqual([step["effect"] for step in path if "effect" in step], ["rethrow", "handle", "suppress"])

    def test_boolean_writes_and_else_if(self):
        result = _java("""
            int a=1;
            if (wide) {boolean shade=false; wide=shade;}
            else {boolean shade=true; wide=shade;}
            if (false) return;
            else if (wide) return;
            else {int b=2;}
        """)
        self.assertEqual([r["events"] for r in result["executions"]], [[0], [0, 1]])
        result = _python("""
            def draw(wide: bool):
                a = 1
                if False: return
                elif not wide: return
                elif wide: b = 2
                else: return
        """)
        self.assertEqual([r["completion"] for r in result["executions"]], ["return", "fallthrough"])

    def test_standalone_calls_and_local_binding(self):
        answer = _python("""
            def dot(value): pass
            def draw(wide):
                try: dot(wide)
                finally: b = 2
        """, "dot(wide)", "b = 2")
        self.assertEqual(answer["status"], "all")
        self.assertIn("standalone calls terminate normally without side effects", answer["assumptions"])
        for body in ("a = 1\n    dot()\n    dot = True\n    b = 2",
                     "a = 1\n    try: raise IndexError()\n    except LookupError as dot: pass\n    dot()\n    b = 2",
                     "a = 1\n    try: raise IndexError()\n    except IndexError as flag: flag = True\n    if flag: b = 2"):
            self.unknown(_python("def dot(): pass\ndef draw(flag):\n    " + body + "\n"))

    def test_cross_snapshot_and_nonstatement_rejection(self):
        source = "def draw():\n    a = 1\n    b = 2\n\ndef note():\n    c = 3\n"
        args, request = _prepare("sheet.py", source, "a = 1", "b = 2")
        foreign = _prepare("sheet.py", source, "a = 1", "b = 2")[1].following
        for marker in ("c = 3", "1", "b =", "a = 1"):
            start = source.index(marker)
            point = args[0].ev.exact_node("sheet.py", start, start + len(marker))
            self.unknown(describe(*args, contract=replace(request, following=(point,))))
        for following in ((), foreign, request.following * 5, list(request.following)):
            self.unknown(describe(*args, contract=replace(request, following=following)))
        self.unknown(describe(*args, contract=replace(request, file="other.py")))
        self.unknown(describe(*args))

    def test_protect_unsupported_continuations(self):
        for body in ("if False: yield 1", "raise", "if wide: paint = color()", "if wide: return 1 / 0",
                     "if wide: flag = True\n    if flag: return", "while wide: wide = False",
                     "try: raise ValueError()\n    except* ValueError: pass"):
            self.unknown(_python("def draw(wide):\n    a = 1\n    " + body + "\n    b = 2\n"))
        self.unknown(_java("int a=1; if(wide) return; if (flag()) {int b=2;}"))
        self.unknown(_java("int a=1; try {if (wide) throw null;} finally {int s=ink();} int b=2;"))

    def test_cache_is_per_snapshot_and_contract_independent(self):
        source = "class Draw {static void paint(){int a=1; try {throw new IllegalArgumentException();}" \
                 "catch(RuntimeException ex){int b=2;} finally {int c=3;}}}"
        file = "Draw.java"
        view = Inspector({file: source})
        before = _query(file, source, "int a=1;", "int b=2;", "int c=3;", view=view)
        saved = deepcopy(before)
        before["witnesses"][0]["steps"][0]["site"].clear()
        before["anchors"].clear()
        before["assumptions"].clear()
        self.assertEqual(_query(file, source, "int a=1;", "int b=2;", "int c=3;", view=view), saved)
        self.assertEqual(_query(file, source, "int a=1;", "int c=3;", "int b=2;", view=view)["status"], "none")
        self.assertEqual(len(view._ensure_flow()._completion_order_cache.results), 1)
        changed = {file: source, "More.java": "class IllegalArgumentException extends RuntimeException {}"}
        for other in (view.updated(changed), Inspector(changed)):
            self.unknown(_query(file, source, "int a=1;", "int b=2;", view=other))
        self.assertEqual(_query(file, source, "int a=1;", "int b=2;", "int c=3;", view=view), saved)

    def test_limits_and_privacy(self):
        source = "".join(f"def draw{i}(neutralFlag):\n    first{i} = 443211\n    last{i} = 9\n" for i in range(36))
        view = Inspector({"ink.py": source})
        for i in range(36):
            fact = _query("ink.py", source, f"first{i} = 443211", f"last{i} = 9", view=view)
            self.assertEqual(fact["status"], "all")
        cache = view._ensure_flow()._completion_order_cache
        self.assertLessEqual(len(cache.results), 32)
        self.assertLessEqual(cache.weight, 4096)
        for token in ("neutralFlag", "first35", "443211", "draw35"):
            self.assertNotIn(token, json.dumps(fact))
        self.unknown(_python("def draw():\n    a = 1\n" + "    pass\n" * 95 + "    b = 2\n"))
        six = "def draw(p,q,r,s,t,u):\n    a = 1\n"
        self.assertEqual(_python(six + "    b = 2\n")["entered"], 64)
        self.unknown(_python(six + "    pass\n" * 32 + "    b = 2\n"))
        self.unknown(_java("int a=1;" + "try {" * 17 + "int b=2;" + "}finally{}" * 17))
