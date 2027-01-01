from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_context import context_json
from tests.test_review_contract import record


MARKERS = "def newpen(n): return n\ndef rub(n): pass\ndef draw(n): pass\n"
FILE = "art.py"
OPTIONS = dict(acquire="newpen", use="draw", release="rub", model="released-use")


def source(steps, helpers="", suffix=""):
    return MARKERS + helpers + "def card(u):\n    " + steps.replace("; ", "\n    ") + suffix + "\n"


def answer(src, *, point="draw(x)", **opts):
    pos = src.encode().rindex(point.encode())
    req = Request(FILE, pos, pos + len(point.encode()), "handle_state", dict(OPTIONS, **opts))
    return Inspector({FILE: src}).decide(req).to_dict()


def fact(src, **opts):
    return answer(src, **opts)["answer"]["facts"]["handle_state"]


class HandleState(TestCase):
    def test_separate_identity_and_overwrite(self):
        for steps, released, lost in (
            ("x = newpen(1); rub(x); x = newpen(1)", "absent", "absent"),
            ("x = newpen(1); x = newpen(1)", "absent", "present"),
            ("x = newpen(1); x = x", "absent", "absent"),
            ("x = newpen(1); y = x; rub(y)", "present", "absent"),
            ("x = newpen(1); y = x; x = newpen(1); y = x; rub(y)", "present", "present"),
        ):
            src = source(steps + "; draw(x)")
            self.assertEqual(fact(src)["comparison"], released, src)
            self.assertEqual(fact(src, model="lost-reference")["comparison"], lost, src)

    def test_effect_before_projected_return_and_reuse(self):
        helpers = ("def wipe(a): rub(a)\n"
                   "def tidy(a, b):\n    c = b\n    wipe(c)\n    return a\n")
        src = source("x = newpen(1); y = newpen(2); z = tidy(x, y); w = tidy(z, x); draw(x)",
                     helpers, "\n    extra(x)")
        result = fact(src)
        self.assertEqual(result["comparison"], "present")
        self.assertEqual(result["summaries"], 2)
        calls = [e for e in result["events"] if e["role"] == "release"]
        self.assertEqual([e["handle"] for e in calls], [1, 0])
        for e in calls:
            names = [src[p["byteOffset"]["start"]:p["byteOffset"]["end"]] for p in e["sites"]]
            self.assertEqual(names[1:], ["wipe(c)", "rub(a)"])

    def test_unknown_without_partial_evidence(self):
        for code, helpers in (
            ("if u: rub(x)", ""), ("other(x)", ""), ("z = x + 1", ""),
            ("x = u", ""), ("z = stash(x)", "def stash(a): return newpen(1)\n"),
            ("fade(x)", "def fade(a): fade(a)\n"),
            ("rub(x)", "def rub(z): pass\n"), ("draw = rub", ""),
            ("rub(x)", "def spare(x): pass\n\ndef newpen(y): return y\n"),
        ):
            src = source("x = newpen(2); " + code + "; draw(x)", helpers)
            result = fact(src)
            self.assertEqual((result["status"], result["handles"], result["events"]),
                             ("unsupported", [], []), src)

    def test_explicit_roles_and_use_only(self):
        src = source("x = newpen(1); rub(x); draw(x)")
        for opts in (dict(release="draw"), dict(model="guess"), dict(extra=5), dict(use=[]),
                     dict(use="a.b"), dict(use="")):
            self.assertEqual(answer(src, **opts)["reason"], "invalid_input")
        for point in ("rub(x)", "newpen(1)", "x"):
            self.assertEqual(answer(src, point=point)["reason"], "unsupported")
        self.assertEqual(fact(src.replace("rub(n): pass", "rub(n): draw(n)"))["comparison"], "unknown")

    def test_limits_distinguished(self):
        helpers = "".join(f"def step{i}(a): step{i + 1}(a)\n" for i in range(6))
        helpers += "def step6(a): draw(a)\n"
        sources = [source("x = newpen(1); step0(x); draw(x)", helpers),
                   source("x = newpen(2); " * 33 + "draw(x)"),
                   source("x = newpen(1); " + "draw(x); " * 48 + "draw(x)")]
        for src in sources:
            result = answer(src)
            self.assertEqual(result["reason"], "exhausted")
            self.assertFalse(result["answer"]["facts"]["handle_state"]["events"])

    def test_review_sites_and_privacy(self):
        src = source("x = newpen(9321); x = newpen(1); draw(x)")
        row = record(FILE, src, "draw(x)", start=src.rindex("draw(x)"))
        report = review(None, {FILE: src.encode()}, [row], facts="handle_state", captures="X",
                        contract=dict(OPTIONS, model="lost-reference"))
        compact = context_json(report)
        self.assertIn(b'"role":"lost"', compact)
        self.assertNotIn(b'9321', compact)
