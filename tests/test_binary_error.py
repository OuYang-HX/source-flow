"""Inert drawing coordinates under explicit binary rounding contracts."""
from copy import deepcopy
from unittest import TestCase

from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from jstring.shape_schema import digest
from tests.test_review_contract import record

FACT, QUEUE = "argument_policy", "argument-policy"
OPTIONS = dict(model="binary-error", format="binary64", index=0, tolerance="0")
SITE = "show(point)"


def drawing(expr):
    return f"def paint():\n    point = {expr}\n    show(point)\n"


class BinaryError(TestCase):
    def check(self, path, src, expected, **changes):
        report = review(None, {path: src.encode()}, [record(path, src, SITE)], whole_match=True,
                        facts=FACT, contract=dict(OPTIONS, **changes))
        f = report["items"][0]["after"]["facts"][FACT]
        self.assertEqual(f["comparison"], expected, f.get("reasons"))
        self.assertEqual(bool(select(report, QUEUE)[0]), expected != "absent")
        return report, f

    def test_signed_rounding_and_exact_binary(self):
        for value, sign in (("0.2", 1), ("0.3", -1), ("2.0 / 3.0", -1), ("0.625", 0)):
            with self.subTest(value=value):
                _, f = self.check("pad.py", drawing(value), "present" if sign else "absent")
                self.assertEqual(f["direction"], sign)
                self.assertTrue(f["steps"])
                for step in f["steps"]:
                    self.assertTrue({"op", "rounding", "error", "sources", "site"} <= step.keys())
                    self.assertIn("byteOffset", step["site"])

    def test_python_helper_reassignment_and_cancellation(self):
        src = """def tintBand(a, b):
    return a * b
def paint():
    tint = 0.37
    point = tintBand(tint, 2.0)
    point = point - (tint + tint)
    show(point)
"""
        _, f = self.check("pad.py", src, "absent")
        self.assertEqual(f["direction"], 0)
        self.check("pad.py", src.replace("point - (tint + tint)", "point - tint"), "present")

    def test_script_rounding_survives_exact_decimal_cancellation(self):
        src = """function joinInk(a,b) { return a + b; }
function paint() {
    let stripe = 0.2;
    let point = joinInk(stripe, 0.4);
    point = point - 0.6;
    show(point);
}"""
        report, f = self.check("pad.js", src, "present")
        self.assertEqual(f["direction"], 1)
        for token in (b"joinInk", b"stripe", b"0.6"):
            self.assertNotIn(token, context_json(report, queue=QUEUE))
        _, tolerated = self.check("pad.js", src, "absent", tolerance="0.000001")
        self.assertEqual(tolerated["direction"], 1)

    def test_binary32_halfway_rounds_to_even_at_tolerance(self):
        # The next float above 1024 is 2^-13 away. Half that spacing rounds down.
        src = "void paint(void) { float point = 1024.0f + 0.00006103515625f; show(point); }"
        for tol, result in (("0.00006103515625", "absent"), ("0.00006103515624", "present")):
            _, f = self.check("pad.c", src, result, format="binary32", tolerance=tol)
            self.assertEqual(f["direction"], -1)

    def test_native_single_precision_and_wrong_width(self):
        for path, src in (
            ("Pad.java", "class Pad { static void paint() { float point = 0.1f; show(point); } }"),
            ("pad.c", "void paint(void) { float point = 0.1f; show(point); }"),
            ("pad.rs", "fn paint() { let point: f32 = 0.1f32; show(point); }"),
        ):
            with self.subTest(path=path):
                _, f = self.check(path, src, "present", format="binary32")
                self.assertEqual(f["direction"], 1)
                self.check(path, src, "unknown")
        self.check("pad.py", drawing("0.1"), "unknown", format="binary32")

    def test_unresolved_and_recursive_or_shadowed_helpers(self):
        helper = "def wash(a):\n    return a\n"
        call = drawing("wash(0.25)")
        shadow = call.replace("    point =", "    wash = 0.5\n    point =")
        for src in (call, helper.replace("return a", "return wash(a)") + call,
                    helper + shadow, drawing("0.75 / (0.5 - 0.5)")):
            self.check("pad.py", src, "unknown")
        self.check("pad.js", "function paint(){ let point = 0.5 / 0.0; show(point); }", "unknown")

    def test_retagged_boolean_is_not_a_numeric_error(self):
        report, f = self.check("pad.py", drawing("0.75 * 0.5"), "absent")
        changed, forged = deepcopy((report, f))
        forged["steps"][-1]["error"] = False
        forged["evidenceTag"] = digest({k: v for k, v in forged.items() if k != "evidenceTag"})
        self.assertTrue(select(changed, QUEUE)[0])
        self.assertFalse(select(report, QUEUE)[0])

    def test_skip_unrelated_literals_and_use_correct_argument(self):
        src = drawing("0.1").replace("point =", "other = 1.0\n    point =")
        _, f = self.check("pad.py", src, "present")
        self.assertEqual(len(f["steps"]), 1)
        src = src.replace(SITE, "show(other, point)")
        report = review(None, {"pad.py": src.encode()}, [record("pad.py", src, "show(other, point)")],
                        whole_match=True, facts=FACT, contract=dict(OPTIONS, index=1))
        self.assertEqual(report["items"][0]["after"]["facts"][FACT]["comparison"], "present")

    def test_reused_precision_does_not_share_policy_or_output(self):
        from jstring import Inspector, Request
        src = drawing("0.3")
        start = src.index(SITE)
        requests = [Request("pad.py",start,start+len(SITE),FACT,dict(OPTIONS,tolerance=t))
                    for t in ("0","0.01","0")]
        view = Inspector({"pad.py":src})
        rows = [r.answer["facts"][FACT] for r in view.decide_many(requests)]
        self.assertEqual([f["comparison"] for f in rows],["present","absent","present"])
        rows[0]["steps"].clear()
        self.assertTrue(rows[1]["steps"])
        self.assertTrue(rows[2]["steps"])

    def test_nonfinite_excessive_and_rounded_zero(self):
        for value in ("1e309", "2.0 / 1e-500", "1e-9999", "1e-1000 * 1e-1000 * 1e-1000"):
            with self.subTest(value=value):
                self.check("pad.py", drawing(value), "unknown")

    def test_bad_type_mixed_units_and_shadowed_helper(self):
        self.check("pad.py", drawing("1 + 1.0"), "unknown")
        self.check("pad.js", "function paint(){ const point=1n+0.5; show(point); }", "unknown")
        self.check("pad.py", "def tone(x): return x\n"+drawing("tone(0.3)").replace(
            "point =", "tone = 0.2\n    point ="), "unknown")
