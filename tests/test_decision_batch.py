"""Development checks for ordered value requests over inert source strings."""
from sys import getrecursionlimit
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector, Reason, Request
from jstring.decision_errors import Exhausted, RetryIndividually, is_strict, probe_strings, require_individual
from jstring.snapshot import Memo


def queries(source, *expressions):
    return [Request("a.py", source.rindex(x), source.rindex(x) + len(x), "value")
            for x in expressions]


class ValueBatch(TestCase):
    def setUp(self):
        self.source = 'def colors():\n    x = "red"\n    y = "blue"\n    return x + y, y + x, 42\n'
        self.view = Inspector({"a.py": self.source})
        self.a, self.b, self.n = queries(self.source, "x + y", "y + x", "42")
        self.ev = self.view.evaluator

    def test_order_and_duplicates(self):
        items = [self.b, self.n, self.a, self.b]
        expected = [Inspector({"a.py": self.source}).decide(i) for i in items]
        with patch.object(self.ev, "at_many", wraps=self.ev.at_many) as calls:
            result = self.view.decide_many(iter(items))
            self.assertEqual(result, expected)
            calls.assert_called_once_with("a.py", [(i.start, i.end, None) for i in (self.b, self.a)])
        result[0].answer["facts"]["value"]["explanation"]["steps"].clear()
        self.assertEqual(result[3], expected[3])
        self.assertEqual(self.view.decide(self.b), expected[3])

    def test_failures(self):
        original = self.ev.at_many

        def limited(file, ranges):
            if any(start == self.a.start for start, _, _ in ranges):
                raise Exhausted("individual limit")
            return original(file, ranges)

        with patch.object(self.ev, "at_many", limited):
            result = self.view.decide_many([self.a, self.b, self.n])
            self.assertEqual([i.reason for i in result], [Reason.EXHAUSTED, Reason.SOLVED, Reason.SOLVED])
        with patch.object(self.ev, "at_many", side_effect=ValueError("unexpected")):
            with self.assertRaisesRegex(ValueError, "unexpected"):
                self.view.decide_many([self.a, self.b])
        self.assertFalse(is_strict())
        require_individual()

    def test_java_multifile_and_actual_stack_overflow(self):
        # The Java forward pass stops at the last selected statement. Only
        # the second selection traverses a deeply nested sequence of blocks.
        depth = getrecursionlimit() // 2 + 10
        for nesting, sizes in ((0, [2]), (depth, [2, 1, 1])):
            source = ('class A { String f(){String x = "a"; String y = "b"; String z = x + y; '
                      + "{" * nesting + ";" + "}" * nesting + ' return y + x;} }')
            files = {"A.java": source, "B.java": "class B {}"}
            view = Inspector(files)
            items = [Request("A.java", i.start, i.end, "value") for i in queries(source, "x + y", "y + x")]
            expected = [Inspector(files).decide(i) for i in items]
            self.assertEqual(expected[0].reason, Reason.SOLVED)
            with patch.object(view.evaluator, "at_many", wraps=view.evaluator.at_many) as calls:
                self.assertEqual(view.decide_many(items), expected)
                self.assertEqual([len(c.args[1]) for c in calls.call_args_list], sizes)

    def test_probe_exits_before_memo_and_resets(self):
        memo = Memo()
        memo._work = 7
        with self.assertRaises(RetryIndividually), probe_strings():
            memo.resolve("first", lambda: self.fail("unexpected expansion"))
        self.assertEqual(memo._work, 7)
        require_individual()

    def test_definition_calls_keep_individual_budgets(self):
        source = 'def add(x):\n    return x + "!"\nfirst = add("a")\nsecond = add("b")\n'
        view = Inspector({"a.py": source})
        items = queries(source, 'add("b")', 'add("a")')
        expected = [Inspector({"a.py": source}).decide(i) for i in items]
        with patch.object(view.evaluator, "at_many", wraps=view.evaluator.at_many) as calls:
            self.assertEqual(view.decide_many(items), expected)
            self.assertEqual([len(call.args[1]) for call in calls.call_args_list], [2, 1, 1])

    def test_batch_limit_and_malformed_input(self):
        with patch.object(self.ev, "at_many", wraps=self.ev.at_many) as calls:
            with self.assertRaises(Exhausted):
                self.view.decide_many([self.a] * 2049)
            calls.assert_not_called()
        bad = Request("a.py", True, 4, "value")
        items = [self.a, bad, self.b, Request("a.py", 0, 1, "value", {})]
        self.assertEqual(self.view.decide_many(items), [self.view.decide(i) for i in items])
        self.assertEqual(len(self.view.decide_many([self.n] * 2048)), 2048)

    def test_file_boundaries_and_legacy_results(self):
        view = Inspector({"a.py": self.source, "b.py": self.source})
        group = [self.a, self.b]
        group += [Request("b.py", item.start, item.end, "value") for item in (self.b, self.a)]
        with patch.object(view.evaluator, "at_many", wraps=view.evaluator.at_many) as calls:
            result = view.decide_many(group)
            self.assertEqual([c.args[0] for c in calls.call_args_list], ["a.py", "b.py"])
        self.assertEqual([d.answer for d in result],
                         [view.at(i.file, i.start, i.end, facts="value") for i in group])

    def test_java_field_cache_and_legacy_batch(self):
        source = 'class A { static final String S = "z"; String f(){String x = S + "a"; return S + "b";} }'
        files = {"A.java": source}
        view = Inspector(files)
        items = [Request("A.java", i.start, i.end, "value") for i in queries(source, 'S + "a"', 'S + "b"')]
        expected = [Inspector(files).decide(i) for i in items]
        with patch.object(view.evaluator, "at_many", wraps=view.evaluator.at_many) as calls:
            self.assertEqual(view.decide_many(items), expected)
            self.assertEqual([len(c.args[1]) for c in calls.call_args_list], [2, 1, 1])
            calls.reset_mock()
            rows = view.at_many("A.java", [(i.start, i.end) for i in items], facts="value")
            self.assertEqual(rows, [d.answer for d in expected])
            self.assertEqual([len(c.args[1]) for c in calls.call_args_list], [2])
