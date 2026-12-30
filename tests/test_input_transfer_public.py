"""Public copy-route contracts for text-only classroom drawing code."""
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from jstring import Inspector, Request, Reason
from jstring.contracts import parse
from jstring.decision_errors import is_strict
from jstring.direct_calls import IndexLimit


FACT = "input_transfer"
LEAF = "def dot(ink): return ink\n"
CALLER = "from canvas import dot\ndef mark(color, pen):\n    shade = color\n    return dot(shade)\n"


def area(text, key):
    a = text.encode().index(key.encode())
    return a, a + len(key.encode())


class TransferAPI(unittest.TestCase):
    def setUp(self):
        self.site = "canvas.py"
        self.start, self.end = area(LEAF, "ink")
        self.files = {self.site: LEAF, "labels.py": CALLER}
        self.view = Inspector(self.files)

    def ask(self, key="color"):
        a, b = area(CALLER, key)
        return Request(self.site, self.start, self.end, FACT,
                       dict(entry=dict(file="labels.py", start=a, end=b)))

    def test_two_explicit_roles_same_read(self):
        first, second = self.ask(), self.ask("pen")
        with patch("jstring.callers.Callers._build", autospec=True,
                   side_effect=self.view._ensure_callers().__class__._build) as build:
            results = self.view.decide_many([first, second, first])
        self.assertEqual(build.call_count, 1)
        self.assertIsNone(self.view._dataflow)
        self.assertTrue(all(r.reason == Reason.SOLVED for r in results))
        a, b, c = [r.answer["facts"][FACT] for r in results]
        self.assertEqual([v["comparison"] for v in (a, b, c)], ["all-copies", "no-copy", "all-copies"])
        self.assertEqual(a["routes"][0]["relation"], "entry")
        self.assertEqual(b["routes"][0]["relation"], "other")
        a["routes"][0]["origin"]["byteOffset"].clear()
        self.assertEqual(c, self.view.assess(self.site, self.start, self.end, fact=FACT,
                                            contract=first.contract)["facts"][FACT])
        self.assertNotEqual(a, c)

    def test_snapshot_update(self):
        first = self.ask()
        original = self.view.decide(first)
        change = {"labels.py": CALLER.replace("shade = color", "shade = 60712")}
        self.assertEqual(self.view.updated(change).decide(first).reason, Reason.INVALID_INPUT)
        following = self.view.updated({**self.files, **change})
        answer = following.decide(first)
        self.assertEqual(answer.reason, Reason.SOLVED)
        changed = answer.answer["facts"][FACT]
        self.assertEqual(changed["comparison"], "no-copy")
        self.assertEqual(changed["routes"][0]["relation"], "literal")
        self.assertEqual(self.view.decide(first), original)
        self.assertEqual(Inspector({**self.files, **change}).decide(first), answer)

    def test_missing_anchor_or_bad_shape(self):
        anchor = self.ask().contract["entry"]
        for contract in [None, {}, dict(entry=[]), dict(entry=dict(anchor, start=False)),
                         dict(entry=dict(anchor, end=anchor["end"]-1)),
                         dict(entry=dict(anchor, file="missing.py")), dict(entry=anchor, override=True)]:
            r = self.view.decide(Request(self.site, self.start, self.end, FACT, contract))
            self.assertEqual(r.reason, Reason.INVALID_INPUT)
        no_contract = self.view.at(self.site, self.start, self.end, facts=FACT)
        self.assertFalse(no_contract["facts"][FACT]["complete"])
        self.assertIsNone(self.view._callers)
        broken = Inspector({**self.files, "labels.py": b"\xff"})
        self.assertEqual(broken.decide(self.ask()).reason, Reason.INVALID_SOURCE)
        self.assertEqual(parse(json.dumps(self.ask().contract))["entry"]["file"],
                         str(Path("labels.py").absolute()))

    def test_unsupported_and_exhaustion(self):
        request = self.ask()
        self.assertEqual(self.view.decide(self.ask("shade")).reason, Reason.UNSUPPORTED)
        callers = self.view._ensure_callers()
        with patch.object(callers.resolver, "resolve", side_effect=IndexLimit()):
            result = self.view.decide(request)
            self.assertEqual(result.reason, Reason.EXHAUSTED)
        self.assertEqual(result, self.view.decide(request))
        self.assertFalse(result.answer["facts"][FACT]["routes"])
        self.assertTrue(result.diagnostics)

    def test_unexpected_error_surfaces_without_a_cached_abstention(self):
        callers = self.view._ensure_callers()
        problem = ValueError("unknown")
        with patch.object(callers.resolver, "resolve", side_effect=problem):
            with self.assertRaises(ValueError) as caught:
                self.view.decide(self.ask())
            with self.assertRaisesRegex(ValueError, "unknown"):
                self.view.assess(self.site, self.start, self.end, fact=FACT, contract=self.ask().contract)
        self.assertIs(caught.exception, problem)
        self.assertFalse(is_strict())
        self.assertEqual(self.view.decide(self.ask()).reason, Reason.SOLVED)

    @staticmethod
    def exercise(source, extension):
        file = "palette." + extension
        start, end = area(source, "color")
        ink = area(source, "ink")
        view = Inspector({file: source})
        q = Request(file, *ink, FACT, {"entry": dict(file=file, start=start, end=end)})
        first, second = view.decide_many([q, q])
        if first != second or is_strict():
            raise AssertionError("state changed on replay")
        return first

    def test_legacy_parameter_mapping(self):
        base = "function dot(ink) { return ink; } function paint(color, fill) { "
        for statement in ["arguments[1] = color; return dot(fill);",
                          "arguments[0] = 5; return dot(color);",
                          "let a = arguments; a[0] = fill; return dot(color);"]:
            result = self.exercise(base + statement + " }", "js")
            self.assertEqual(result.reason, Reason.UNSUPPORTED)
            self.assertEqual(result.answer["facts"][FACT]["routes"], [])
        result = self.exercise(base + "let args = 1; return dot((color)); }", "js")
        self.assertEqual(result.reason, Reason.SOLVED)

    def test_raw_assignment_wrappers(self):
        base = "function dot(ink: number) { return ink; } function paint(color: number) { "
        for expr in ["color as number", "(color)!", "(7 as number)", "color satisfies number"]:
            for expr_use in ("let x = " + expr + "; return dot(x);", "return dot(" + expr + ");"):
                result = self.exercise(base + expr_use + " }", "ts")
                self.assertEqual(result.reason, Reason.UNSUPPORTED, expr_use)
        source = ("class Paint { static Integer dot(Integer ink) { return ink; }"
                  "static Integer paint(Integer color) {Integer x = (Integer) (color); return dot(x);} }")
        self.assertEqual(self.exercise(source, "java").reason, Reason.UNSUPPORTED)

    def test_local_construction_limits(self):
        long = LEAF + "def paint(color):\n" + "    local = color\n" * 260 + "    return dot(local)\n"
        result = self.exercise(long, "py")
        self.assertEqual(result.reason, Reason.EXHAUSTED)
        self.assertFalse(result.answer["facts"][FACT]["complete"])
