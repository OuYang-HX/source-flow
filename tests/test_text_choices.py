"""Independent call-free path examples, failure categories and privacy checks."""
from dataclasses import replace
import json
from textwrap import indent
import unittest
from unittest.mock import patch

from jstring import Inspector, Reason, Request
from jstring.review import review
from jstring.review_context import context_json
from tests.test_review_contract import record

OPT = {"boundary": "function", "choices": "boolean-text"}
FACT = "argument_sources"
PY = '''def paint(s):
    x = 'pa' if s else 'p'
    y = 'ge' if s else 'age'
    tone = x + y
    return tone
'''
AXES = '''def paint(day, wide, done):
    if done:
        return "done"
    tone = "blue"
    if day and not wide:
        tone = "violet"
    return tone
'''


def case(src=PY, ext="py", name="tone"):
    file = "Paint." + ext
    data = src.encode()
    index = data.rindex(name.encode())
    return Inspector({file: data}), Request(file, index, index + len(name.encode()), FACT, OPT)


def ask(*args, **kw):
    view, request = case(*args, **kw)
    return view.decide(request)


def part(response):
    return response.answer["facts"][FACT]


class TextChoices(unittest.TestCase):
    def solved(self, src, kind, rows, excluded=(), **kw):
        decision = ask(src, **kw)
        self.assertEqual(decision.reason, Reason.SOLVED, decision.diagnostics)
        f = part(decision)
        self.assertTrue(f["complete"] and f["assumptions"] and f["evidence"])
        self.assertEqual((f["comparison"], f["groups"], f["excluded"]), (kind, rows, list(excluded)))
        self.assertEqual(sorted([i for group in rows for i in group]+list(excluded)), list(range(f["inputs"])))
        self.assertLessEqual(f["steps"], 32768)
        return [(x["changesValue"], x["changesReach"]) for x in f["parameters"]]

    def refused(self, src, reason=Reason.UNSUPPORTED, **kw):
        d = ask(src, **kw)
        self.assertEqual(d.reason, reason, d.diagnostics)
        f = part(d)
        self.assertEqual(f["comparison"], "unknown")
        self.assertTrue(d.diagnostics)
        self.assertFalse(f["complete"] or f["groups"] or f["excluded"] or f["parameters"] or f["evidence"])

    def test_concatenation_preserves_correlated_choices(self):
        self.assertEqual(self.solved(PY, "fixed", [[0, 1]]), [(False, False)])
        other = PY.replace("paint(s)", "paint(s, k)").replace("'ge' if s", "'ge' if k")
        self.assertEqual(self.solved(other, "varies", [[0, 3], [1], [2]]), [(True, False)] * 2)

    def test_only_a_join_of_reaching_rows_counts(self):
        self.assertEqual(self.solved(AXES, "varies", [[0, 2, 3], [1]], range(4, 8)),
                         [(True, False), (True, False), (False, True)])
        kept = "def paint(s):\n    if not s: return 't'\n    tone = 'a' if s else 'b'\n    return tone\n"
        self.assertEqual(self.solved(kept, "fixed", [[1]], [0]), [(False, True)])
        none = kept.replace("not s", "not s or s")
        self.assertEqual(self.solved(none, "unreachable", [], [0, 1]), [(False, False)])

    def test_consistent_cross_language_masks(self):
        body = ('String l = flag ? "m" : "ma"; String r = flag ? "ap" : "p"; '
                'String tone = (l + r); return tone;')
        for ext in ["java", "js", "ts", "tsx", "ets"]:
            if ext == "java":
                src = "class Paint { static String label(boolean flag) {" + body + "}}"
            else:
                signature = "(flag)" if ext == "js" else "(flag: boolean): string"
                src = "function label" + signature + "{" + body.replace("String ", "let ") + "}"
            with self.subTest(ext=ext):
                self.solved(src, "fixed", [[0, 1]], ext=ext)
                src = src.replace('return tone;', 'draw(tone); return "end";')
                self.solved(src, "fixed", [[0, 1]], ext=ext)

    def test_negated_conditions_and_lexical_declarations(self):
        java = '''class Paint {
        String mark(boolean hot, boolean dark) {
            String tone;
            if (!hot || dark) { tone = "pale"; } else { tone = "deep"; }
            if (dark) return "skip";
            return tone;
        }}'''
        self.assertEqual(self.solved(java, "varies", [[0], [1]], [2, 3], ext="java"),
                         [(True, False), (False, True)])
        js = 'function f(x){let tone="a"; if(x){const tone="b";} return tone;}'
        self.solved(js, "fixed", [[0, 1]], ext="js")

    def test_normalized_bindings_and_utf8_ranges(self):
        self.solved("def p(flag):\n    K='橙'\n    K='紫' if flag else '橙'\n    return K\n",
                    "varies", [[0], [1]], name="K")
        self.refused("# coding: latin-1\n" + PY)

    def test_python_private_names_can_alias_explicit_class_prefix(self):
        paint = """def paint(day):
    _Pen__tone = 'sky'
    if day: __tone = 'sun'
    return _Pen__tone
"""
        self.solved(paint, "fixed", [[0, 1]], name="_Pen__tone")
        method = "class Pen:\n    @staticmethod\n" + indent(paint, "    ")
        self.solved(method, "varies", [[0], [1]], name="_Pen__tone")
        self.solved(method.replace("if day: __tone", "if day: __ｔone"), "varies", [[0], [1]], name="_Pen__tone")
        nested = "class Pen:\n    def palette(self):\n" + indent(paint, "        ")
        self.solved(nested, "varies", [[0], [1]], name="_Pen__tone")

    def test_no_arbitrary_read_or_preceding_side_effect(self):
        for end in ("    return 'a'+tone\n", "    return o.draw(tone)\n", "    draw(2,tone)\n",
                    "    draw(tone)\n    draw=False\n", "    other()\n    return tone\n"):
            with self.subTest(end=end):
                self.refused(PY.replace("    return tone\n", end))
        self.refused("function f(a){const tone='x'; draw(tone); let draw;}", ext="js")
        self.solved(PY.replace("return tone", "last = tone\n    return last"), "fixed", [[0, 1]])
        self.solved(PY.replace("return tone", "paint_page(tone)"), "fixed", [[0, 1]])

    def test_explicitly_refuses_unresolved_and_nontext_inputs(self):
        for expr in ("get_tone(s)", "['a','b'][s]", "s", "s + 'b'", "'a' if s else 1", "f'{s}'"):
            with self.subTest(expr=expr):
                self.refused(PY.replace("x + y", expr))
        self.refused("def paint(s):\n    if s: tone='a'\n    return tone\n")
        self.refused("def paint(s):\n    tone='a'\n    while s: tone='b'\n    return tone\n")
        self.refused("def paint(s):\n    tone='a'\n    def sub(): return 'b'\n    return tone\n")
        self.refused('int page(int f) {int tone = f; return tone;}', ext="c")

    def test_simple_go_local(self):
        self.solved("package p\nfunc mark(s bool) string {tone:=\"x\";return tone}\n",
                    "fixed", [[0, 1]], ext="go")

    def test_eight_axes_keep_aligned_pairs_and_an_independent_reference(self):
        src = ("def f(a,b,c,d,e,f,g,h):\n    if h: return 'x'\n"
               "    x='a' if (a or b) and (c or d) else 'b'\n"
               "    y='c' if not e or (f and g) else 'd'\n    tone=x+y\n    return tone\n")
        expected = {}
        for row in range(128):
            a, b, c, d, e, f, g = (bool(row & (1 << i)) for i in range(7))
            value = ((a or b) and (c or d), not e or (f and g))
            expected.setdefault(value, []).append(row)
        self.assertEqual(self.solved(src, "varies", list(expected.values()), range(128, 256)),
                         [(True, False)] * 7 + [(False, True)])
        self.refused(src.replace("g,h", "g,h,i"), Reason.EXHAUSTED)

    def test_growth_and_work_have_independent_limits(self):
        for n, outcome in ((10, "ok"), (11, "stop")):
            src = "def f():\n    tone='p'\n" + n * "    tone=tone+tone\n" + "    return tone\n"
            if outcome == "ok":
                self.solved(src, "fixed", [[0]])
            else:
                self.refused(src, Reason.EXHAUSTED)
        with patch("jstring.text_choices._MAX_TOTAL", 2):
            self.refused(PY, Reason.EXHAUSTED)
        with patch("jstring.text_choices._MAX_EVIDENCE", 2):
            self.refused(PY, Reason.EXHAUSTED)
        with patch("jstring.guards._MAX_STEPS", 1):
            self.refused(PY, Reason.EXHAUSTED)

    def test_invalid_requests_and_unexpected_failures_are_distinct(self):
        view, req = case()
        for opt in (dict(OPT, returns="expressions"), dict(choices="boolean-text"),
                    dict(OPT, choices=True), dict(OPT, boundary="global")):
            self.assertEqual(view.decide(replace(req, contract=opt)).reason, Reason.INVALID_INPUT)
        missing = view.assess(req.file, req.start+1, req.end, fact=FACT, contract=OPT)["facts"][FACT]
        self.assertEqual((missing["scope"], missing["complete"]), ("boolean-text", False))
        with patch("jstring.text_choices._TextPaths.choices", side_effect=ValueError("solver defect")):
            with self.assertRaisesRegex(ValueError, "solver defect"):
                view.decide(req)
        self.assertEqual(Inspector({req.file: b"\xff"}).decide(req).reason, Reason.INVALID_SOURCE)

    def test_repeated_decisions_do_not_share_public_containers(self):
        view, req = case(AXES)
        a, b = view.decide_many([req, req])
        self.assertEqual(a, b)
        part(a)["groups"][0].clear()
        part(a)["parameters"][0].clear()
        self.assertEqual(b, view.decide(req))
        self.assertNotIn("violet", json.dumps(b.to_dict()))

    def test_report_keeps_only_axis_numbers(self):
        files = {"a.py": AXES.encode()}
        rows = [record("a.py", AXES, "tone")]
        report = review({}, files, rows, captures="X", facts=FACT, contract=OPT)
        text = json.dumps(json.loads(context_json(report)), separators=(",", ":"))
        self.assertIn('"changesValue":[0,1]', text)
        self.assertIn('"changesReach":[2]', text)
        self.assertNotIn("violet", text)
        item, = report["items"]
        item["after"]["facts"][FACT]["parameters"][0]["changesValue"] = "should-not-appear"
        self.assertNotIn("should-not-appear", str(context_json(report)))
