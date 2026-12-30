"""Only explicitly name-preserving snapshots may disregard other spellings."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector, Request, Reason
from jstring.callers import Callers
from jstring.review import review
from jstring.review_context import context_json
from tests.test_review_contract import record
from tests.test_snapshot_components import SNAPSHOT, request

MODEL = dict(SNAPSHOT, resolution="direct-names")
BASIC = ("def mix(x): return x+1\ndef draw(t): return stamp(mix(t))\n"
         "def start(): return draw(42)\n")


def named(src, what="mix(t)", *, file="a.py", argument=True):
    req = request(src, what, file=file, argument=argument)
    return replace(req, contract=dict(req.contract, resolution="direct-names"))


class DirectNameTests(TestCase):
    def test_unrelated_calls_and_original_policy(self):
        src = BASIC + "def preview(): return sample(4)\n"
        item = named(src)
        view = Inspector({"a.py": src})
        strict = request(src, "mix(t)", argument=True)
        initial = view.decide(strict)
        self.assertEqual(initial.reason, Reason.UNSUPPORTED)
        a, b, c = view.decide_many([item, strict, item])
        self.assertEqual((a.reason, b, c), (Reason.SOLVED, initial, a))
        graph = a.answer["facts"]["argument_sources"]
        self.assertEqual(graph["resolution"], "direct-names")
        self.assertEqual(graph["comparison"], "literal-only")
        self.assertEqual((graph["invocations"], graph["unresolvedSites"]), (1, 2))
        self.assertTrue(any("aliases" in s for s in graph["assumptions"]))
        self.assertNotIn("resolution", b.answer["facts"]["argument_sources"])

    def test_same_name_opaque_and_transitive(self):
        src = BASIC.replace("start()", "start(q)").replace("42", "q")
        for tail in ("draw()", "draw(1,2)", "start()", "obj.draw(42)", "values[0](1)"):
            code = src + f"def other(): return {tail}\n"
            with self.subTest(tail=tail):
                result = Inspector({"a.py": code}).decide(named(code))
                self.assertEqual(result.reason, Reason.UNSUPPORTED, result.diagnostics)
                self.assertFalse(result.answer["facts"]["argument_sources"]["nodes"])

    def test_nfkc_and_escaped_names(self):
        src = BASIC + "def other(): return ｄｒａｗ(1,2)\n"
        self.assertEqual(Inspector({"a.py": src}).decide(named(src)).reason, Reason.UNSUPPORTED)
        js = ("function draw(t){return stamp(t+1);} function start(){return draw(2);} "
              "function more(){return dr\\u0061w(1,2);}")
        result = Inspector({"a.js": js}).decide(named(js, "t+1", file="a.js"))
        self.assertEqual(result.reason, Reason.UNSUPPORTED)

    def test_outer_parameter_stays_open_and_mixed(self):
        for suffix, expected in (("", "parameter-component"), ("def third(): return draw(6)\n", "mixed")):
            src = BASIC.replace("start()", "start(q)").replace("42", "q") + suffix
            result = Inspector({"a.py": src}).decide(named(src))
            answer = result.answer["facts"]["argument_sources"]
            self.assertEqual(result.reason, Reason.SOLVED)
            self.assertEqual((answer["comparison"], answer["openParameters"]), (expected, 1))

    def test_cannot_discard_unresolved_data(self):
        for code in (BASIC.replace("42", "other()"), BASIC.replace("x+1", "more(x)")):
            answer = Inspector({"a.py": code}).decide(named(code))
            self.assertEqual(answer.reason, Reason.UNSUPPORTED)
            self.assertEqual(answer.answer["facts"]["argument_sources"]["nodes"], [])

    def test_local_reads_and_limits(self):
        src = "def draw(t):\n    tone=t+4\n    return tone\ndef other(): return stamp(4)\n"
        item = named(src, "tone", argument=False)
        view = Inspector({"a.py": src})
        view._ensure_callers().max_nodes = 2
        self.assertEqual(view.decide(item).reason, Reason.EXHAUSTED)
        self.assertEqual(Inspector({"a.py": src}).decide(item).reason, Reason.SOLVED)
        fixed = src.replace("t+4", "1+4")
        with patch.object(Callers, "index", side_effect=AssertionError):
            decision = Inspector({"a.py": fixed}).decide(named(fixed, "tone", argument=False))
            self.assertFalse(decision.answer["facts"]["argument_sources"]["indexUsed"])

    def test_cpp_selected_operand_is_read_before_its_external_call(self):
        prefix = "int draw(int t){"
        suffix = "}\nint start(){return draw(2);}"
        for body, ok in (("return stamp(t+1);", True), ("stamp(t+1);return t;", True),
                         ("touch(t);return stamp(t+1);", False), ("return stamp(t+1,t);", False),
                         ("again:stamp(t+1);goto again;", False), ("while(t){stamp(t+1);}return 3;", False)):
            src = prefix + body + suffix
            answer = Inspector({"a.cpp": src}).decide(named(src, "t+1", file="a.cpp"))
            with self.subTest(body=body):
                self.assertEqual(answer.reason, Reason.SOLVED if ok else Reason.UNSUPPORTED, answer.diagnostics)

    def test_contract_validation(self):
        item = named(BASIC)
        view = Inspector({"a.py": BASIC})
        for spec in (dict(MODEL, resolution=1), dict(MODEL, resolution="all"),
                     dict(MODEL, boundary="function"), {"resolution": "direct-names"}):
            self.assertEqual(view.decide(replace(item, contract=spec)).reason, Reason.INVALID_INPUT)

    def test_review_context_retains_the_boundaries(self):
        rows = [record("a.py", BASIC, "mix(t)")]
        files = {"a.py": BASIC.encode()}
        result = review(files, files, rows, captures="X", before_records=rows, facts="argument_sources",
                        contract=dict(MODEL, selection="argument"), pending_only=True)
        self.assertEqual(result["summary"]["needsReview"], 1)
        import json
        page = json.loads(context_json(result))
        for side in ("before", "after"):
            facts = page["items"][0][side]["facts"]["argument_sources"]
            self.assertEqual(facts["resolution"], "direct-names")
            self.assertEqual(facts["unresolvedSites"], 1)
            self.assertTrue(facts["conditional"])
