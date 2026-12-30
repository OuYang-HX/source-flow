"""Drawing labels passed through direct helpers on correlated Boolean paths."""
from dataclasses import replace
import json
import unittest
from unittest.mock import patch

from jstring import Reason
from tests.test_text_choices import case, part


def ask(src, ext="py"):
    view, request = case(src, ext)
    return view.decide(replace(request, contract={"boundary": "function", "choices": "composed-text"}))


PAIR = """def pick(flag, light, dark):
    return light if flag else dark
def paint(day, wide, done):
    if done:
        return 'skip'
    left = 'pa'
    if day:
        left = 'p'
    tone = pick(wide, left + 'age', left + 'ge')
    draw(tone)
"""


class ReturnText(unittest.TestCase):
    def solved(self, src, groups, ext="py"):
        decision = ask(src, ext)
        self.assertEqual(decision.reason, Reason.SOLVED, decision.diagnostics)
        fact = part(decision)
        self.assertEqual(fact["scope"], "composed-text")
        self.assertEqual(fact["groups"], groups)
        self.assertFalse(fact["indexUsed"])
        self.assertLessEqual(fact["steps"], 32768)
        self.assertTrue(any(e["role"] == "helper return" for e in fact["evidence"]))
        for row in fact["evidence"]:
            self.assertEqual(set(row), {"role", "file", "line", "byteOffset"})
        return fact

    def refused(self, src, ext="py", reason=Reason.UNSUPPORTED):
        decision = ask(src, ext)
        self.assertEqual(decision.reason, reason, decision.diagnostics)
        fact = part(decision)
        self.assertEqual((fact["scope"], fact["comparison"]), ("composed-text", "unknown"))
        self.assertFalse(fact["complete"] or fact["groups"] or fact["excluded"] or fact["evidence"])

    def test_predecessor_values_reach_the_same_helper(self):
        fact = self.solved(PAIR, [[0, 3], [1], [2]])
        self.assertEqual(fact["excluded"], [4, 5, 6, 7])
        self.assertEqual([(p["changesValue"], p["changesReach"]) for p in fact["parameters"]],
                         [(True, False), (True, False), (False, True)])
        for text in ("pick", "wide", "page", "age", "dark"):
            self.assertNotIn(text, json.dumps(fact))

    def test_nested_calls_rebind_the_same_parameters(self):
        src = """def pick(flag, x, y): return x if flag else y
def shade(x, y, flag): return pick(not flag, y, x)
def paint(day):
    tone = shade('pa', 'p', day) + shade('ge', 'age', day)
    return tone
"""
        self.assertEqual(self.solved(src, [[0, 1]])["comparison"], "fixed")
        self.solved(src.replace("'age', day", "'age', not day"), [[0], [1]])

    def test_direct_primitive_signatures(self):
        for ext in ("js", "ts", "tsx", "ets", "java"):
            if ext == "java":
                src = ('class Paint {static String mark(String x, boolean flag) {return flag ? x : "sky";}'
                       'static String paint(boolean day) {String tone = mark("ink", day); return tone;}}')
            else:
                src = ('function mark(x: string, flag: boolean): string {return flag ? x : "sky";}'
                       'function paint(day: boolean): string {let tone = mark("ink", day); return tone;}')
                if ext == "js":
                    src = src.replace(": string", "").replace(": boolean", "")
            with self.subTest(ext=ext):
                self.solved(src, [[0], [1]], ext)

    def test_no_unresolved_effects_or_recursive_calls(self):
        for expr in ("pick(flag, light, dark)", "light if True else pick(flag, light, dark)",
                     "mix(light)", "palette.light", "other", "light + str(flag)"):
            with self.subTest(expr=expr):
                self.refused(PAIR.replace("light if flag else dark", expr))
        self.refused(PAIR.replace("return light", "draw(dark)\n    return light"))
        self.refused(PAIR.replace("paint(day", "paint(pick, day"))
        self.refused(PAIR.replace("light if flag else dark", "light").replace("left + 'ge'", "mix()"))
        self.refused('class Paint {static String mark(boolean b){return "sky";}'
                     'static String mark(String s){return s;}'
                     'static String paint(boolean b){String tone=mark(b);return tone;}}', "java")

    def test_limits_are_shared_with_caller(self):
        src = """def pair(x): return x + x
def paint(day):
    left = pair('ink')
    tone = pair(left)
    return tone
"""
        with patch("jstring.text_choices._MAX_TOTAL", 17):
            self.refused(src, reason=Reason.EXHAUSTED)
        with patch("jstring.text_choices._MAX_EVIDENCE", 5):
            self.refused(src, reason=Reason.EXHAUSTED)
