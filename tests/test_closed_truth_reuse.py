"""Snapshot-local reuse of successful java32 decisions."""
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector, Reason, Request
from jstring import java_truth


def example(term, file="A.java"):
    prefix = b"class A { boolean f() { return "
    source = prefix + term.encode() + b"; } }"
    request = Request(file, len(prefix), len(prefix) + len(term.encode()), "truth", {"model": "java32"})
    return source, request


class ClosedTruthReuse(TestCase):
    def test_rebuilds_public_proof_in_order(self):
        source, req = example('"紫".length() == 1 && "".isEmpty()')
        view = Inspector({req.file: source})
        expected = Inspector({req.file: source}).decide(req)
        first = view.decide(req)
        self.assertEqual(first.reason, Reason.SOLVED)
        fact = first.answer["facts"]["truth"]
        self.assertEqual(len(fact["evidence"]), 2)
        fact["evidence"][0]["byteOffset"].clear()
        fact["evidence"].reverse()
        fact["assumptions"].clear()
        with patch.object(java_truth._Closed, "solve", side_effect=AssertionError("recomputed")):
            again = view.decide(req)
            self.assertEqual(again, expected)
            again.answer["facts"]["truth"]["evidence"][0].clear()
            self.assertEqual(view.decide(req), expected)

    def test_equal_offsets_and_updates(self):
        yes, a = example("1 < 2")
        no, b = example("2 < 1", "B.java")
        view = Inspector({a.file: yes, b.file: no}, incremental_syntax=True)

        def verdict(snapshot, request):
            return snapshot.decide(request).answer["facts"]["truth"]["verdict"]

        self.assertEqual(verdict(view, a), "always-true")
        self.assertEqual(verdict(view, b), "always-false")
        self.assertEqual(verdict(view.updated({a.file: no}), a), "always-false")
        self.assertEqual(verdict(view, a), "always-true")
        unchanged = view.updated({a.file: yes})
        with patch.object(java_truth._Closed, "solve", side_effect=ValueError("fresh snapshot")):
            with self.assertRaisesRegex(ValueError, "fresh snapshot"):
                unchanged.decide(a)

    def test_no_negative_entries(self):
        for term, reason in (("unknown", Reason.UNSUPPORTED), ("(" * 28 + "true" + ")" * 28, Reason.EXHAUSTED)):
            source, req = example(term)
            view = Inspector({req.file: source})
            self.assertEqual(view.decide(req).reason, reason)
            with patch.object(java_truth._Closed, "solve", side_effect=ValueError("retry")):
                with self.assertRaisesRegex(ValueError, "retry"):
                    view.decide(req)

    def test_bounded_reuse_and_language_check(self):
        source, req = example("1 < 2")
        other, second = example("2 < 1", "B.java")
        view = Inspector({req.file: source, second.file: other})
        with patch.object(java_truth, "_MAX_SOLVED", 1):
            self.assertEqual(view.decide(req).reason, Reason.SOLVED)
            ev = view.evaluator
            node = ev.exact_node(req.file, req.start, req.end)
            self.assertEqual(java_truth.describe(ev, req.file, node, "js")["status"], "unsupported")
            self.assertEqual(view.decide(second).reason, Reason.SOLVED)
            with patch.object(java_truth._Closed, "solve", side_effect=ValueError("evicted")):
                with self.assertRaisesRegex(ValueError, "evicted"):
                    view.decide(req)
