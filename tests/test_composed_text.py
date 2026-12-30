"""Cross the record, call, slot and revision boundaries in a single query."""
from dataclasses import replace
import json
import unittest
from unittest.mock import patch

from jstring import Inspector, Reason, Request
from jstring.review import review
from jstring.review_context import context_json
from tests.test_review_contract import record

QUESTION = {"boundary": "function", "choices": "composed-text"}
FACT = "argument_sources"
BASE = """def join(left, right): return left + right
def ink(day, a, b): return a if day else b
def card(day, skip):
    if skip: return 'ended'
    brush = {'paint': 'f'}
    alias = brush
    alias['paint'] = ink(day, 'fl', 'f')
    end = ink(day, 'ow', 'low')
    draw(10, join(brush['paint'], end), later())
"""
POINT = "join(brush['paint'], end)"


def ask(source=BASE, text=POINT, file="Card.py"):
    data = source.encode()
    at = data.rindex(text.encode())
    request = Request(file, at, at + len(text.encode()), FACT, QUESTION)
    return Inspector({file: data}).decide(request)


def fact(result):
    return result.answer["facts"][FACT]


class ComposedText(unittest.TestCase):
    def test_selected_direct_call_after_an_inert_prefix(self):
        result = ask()
        self.assertEqual(result.reason, Reason.SOLVED, result.diagnostics)
        data = fact(result)
        self.assertEqual((data["comparison"], data["groups"], data["excluded"]), ("fixed", [[0, 1]], [2, 3]))
        roles = {p["role"] for p in data["evidence"]}
        self.assertTrue({"preceding argument", "helper call", "field write", "field read"} <= roles)
        changed = fact(ask(BASE.replace("end = ink(day", "end = ink(not day")))
        self.assertEqual((changed["groups"], changed["excluded"]), ([[0], [1]], [2, 3]))
        for text in ("fl", "brush", "join(", "alias", "ended", "later("):
            self.assertNotIn('"' + text, json.dumps(data))

    def test_unreachable_and_reachable_prefixes_differ(self):
        for prefix in ("before()", "join('x', missing)", "alias", "10"):
            source = BASE.replace("draw(10", "draw(" + prefix)
            with self.subTest(prefix=prefix):
                if prefix in {"alias", "10"}:
                    self.assertEqual(ask(source).reason, Reason.SOLVED)
                else:
                    self.assertEqual(ask(source).reason, Reason.UNSUPPORTED)
                unreachable = source.replace("if skip:", "if skip or not skip:")
                self.assertEqual(fact(ask(unreachable))["comparison"], "unreachable")

    def test_direct_field_selection_and_rejected_argument_shapes(self):
        source = BASE.replace(POINT, "brush['paint']")
        decision = ask(source, "brush['paint']")
        self.assertEqual(decision.reason, Reason.SOLVED, decision.diagnostics)
        self.assertEqual(fact(decision)["groups"], [[0], [1]])
        for change in ("draw(*args,", "draw(other(brush),", "pen.draw(10,"):
            with self.subTest(change=change):
                self.assertEqual(ask(source.replace("draw(10,", change), "brush['paint']").reason,
                                 Reason.UNSUPPORTED)
        self.assertEqual(ask(BASE.replace("join(left, right)", "join(left, right, extra)")).reason,
                         Reason.UNSUPPORTED)

    def test_original_choice_remains_local_and_review_preserves_uncertainty(self):
        file = "Card.py"
        before = {file: BASE.encode()}
        src = BASE.replace("end = ink(day", "end = ink(not day")
        after = {file: src.encode()}
        report = review(before, after, [record(file, src, POINT)], before_records=[record(file, BASE, POINT)],
                        captures="X", facts=FACT, contract=QUESTION)
        row, = report["items"]
        self.assertTrue(row["needsReview"])
        self.assertEqual([row[side]["facts"][FACT]["comparison"] for side in ("before", "after")],
                         ["fixed", "varies"])
        context = json.loads(context_json(report))
        for word in ("brush", "alias", "later(", "join(", "ended"):
            self.assertNotIn(word, str(context))
        at = BASE.encode().rindex(POINT.encode())
        req = Request(file, at, at+len(POINT), FACT, QUESTION)
        view = Inspector(before)
        local = replace(req, contract=dict(QUESTION, choices="boolean-text"))
        result, ref, again = view.decide_many([req, local, req])
        self.assertEqual(ref.reason, Reason.UNSUPPORTED)
        self.assertEqual(result, again)
        fact(result)["groups"].clear()
        self.assertEqual(fact(again)["groups"], [[0, 1]])
        self.assertEqual(view.decide(plain := replace(req, contract={"boundary": "function"})).reason,
                         Inspector(before).decide(plain).reason)

    def test_preceding_helper_calls_and_fields_in_multiple_grammars(self):
        js = """function join(a, b) {return a+b;}
function paint(day) {
    const box = {ink: 'f'};
    const other = box;
    other.ink = day ? 'fl' : 'f';
    const last = day ? 'ow' : 'low';
    draw(join('a', 'b'), join(box.ink, last), later());
}
"""
        for ext in ("js", "ts", "tsx", "ets"):
            with self.subTest(ext=ext):
                code = js if ext == "js" else js.replace("a, b", "a: string, b: string").replace(
                    "(day)", "(day: boolean)")
                answer = ask(code, "join(box.ink, last)", "Card." + ext)
                self.assertEqual(answer.reason, Reason.SOLVED, answer.diagnostics)
                self.assertEqual(fact(answer)["groups"], [[0, 1]])
        java = ('class Card {static String word(boolean x) {return x ? "ink" : "pen";}'
                'static void paint(boolean day) {draw(10, word(day), later());}}')
        self.assertEqual(fact(ask(java, "word(day)", "Card.java"))["groups"], [[0], [1]])

    def test_exhaustion_and_solver_exceptions_are_distinct(self):
        with patch("jstring.guards._MAX_STEPS", 5):
            limited = ask()
        self.assertEqual(limited.reason, Reason.EXHAUSTED)
        self.assertEqual(fact(limited)["groups"], [])
        with patch("jstring.return_text._Returns.prepare", side_effect=RuntimeError("fault")):
            with self.assertRaisesRegex(RuntimeError, "fault"):
                ask()
