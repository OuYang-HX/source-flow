"""Exercise the offline RuleTester reader with independent, synthetic JS text."""

import unittest
from unittest.mock import Mock, patch

from evaluation.quality import ecma_corpus as corpus


SUITE = b'''ruleTester.run("no-unreachable", rule, {
    valid: [
        "function same(x) { return x; var spare; }",
        "while (ok) break;",
        {code: "class Box { value; }"},
    ],
    invalid: [
        {code: "function stop(x) { return x; throw x; }",
         errors: [{messageId: "unreachableCode"}]},
        {code: `function pick(x) {
    return x;
    draw() // test hint
    erase();
}`,
         errors: [{messageId: "unreachableCode", line: 3, column: 5, endLine: 4, endColumn: 13}]},
    ],
});'''


class EcmaCorpusTests(unittest.TestCase):
    def test_original_order_and_out_of_scope_counts(self):
        cases = list(corpus.extract(SUITE))
        self.assertEqual([(case[0]["group"], case[0]["ordinal"]) for case in cases],
                         [("valid", 1), ("valid", 2), ("valid", 3), ("invalid", 1), ("invalid", 2)])
        self.assertEqual([case[0]["scope"] for case in cases],
                         ["function", "script", "class", "function", "function"])
        self.assertEqual([len(case[0]["sites"]) for case in cases], [1, 0, 0, 2, 3])
        counts = corpus.evaluate(cases)["counts"]
        self.assertEqual(counts["valid"]["unscored"], 2)
        self.assertEqual(counts["valid"]["may-reach"], 1)
        self.assertEqual(counts["invalid"]["unreachable"], 2)
        self.assertEqual(counts["diagnostics"]["case-only"], 1)
        self.assertEqual(counts["diagnostics"]["unreachable"], 1)
        self.assertEqual(counts["statements"]["unknown"], 0)

    def test_comment_masking_keeps_asi_statement_at_same_start(self):
        case, source, masked, ranges = list(corpus.extract(SUITE))[-1]
        self.assertNotIn(b"test hint", masked)
        self.assertEqual(len(source), len(masked))
        self.assertEqual([s for s, _ in ranges], [s for s, _ in case["sites"]])
        start, end = ranges[1]
        self.assertEqual(masked[start:end], b"draw()")
        parser = corpus.Parser(corpus.Language(corpus.tree_sitter_javascript.language()))
        with self.assertRaisesRegex(ValueError, "boundaries"):
            corpus.query_sites(parser, masked, case["scope"], case["sites"][1:])

    def test_cases_and_diagnostic_ranges_are_different_denominators(self):
        code = "a\n猫😃abc".encode()
        start = len("a\n猫😃".encode())
        self.assertEqual(corpus.byte_offset(code, 2, 4), start)
        with self.assertRaises(ValueError):
            corpus.byte_offset(code, 2, 3)  # between surrogate code units
        span = dict(line=2, column=4, endLine=2, endColumn=7)
        outside = dict(start=start-1, end=start+1, outcome="unreachable")
        inside = dict(start=start, end=start+3, outcome="may-reach")
        self.assertEqual(corpus.any_unreachable([outside, inside]), "unreachable")
        self.assertEqual(corpus.match_range(span, code, [outside, inside]), "may-reach")
        self.assertEqual(corpus.match_range(span, code, [outside]), "unscored")

    def test_untrusted_code_and_unrecognized_expectations_fail_closed(self):
        for raw in (
            SUITE.replace(b"draw()", b"${expression()}"),
            SUITE.replace(b"draw()", b"\\n"),
            SUITE.replace(b"unreachableCode", b"different"),
            SUITE.replace(b"ruleTester.run", b"someone.run"),
        ):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                list(corpus.extract(raw))
        with patch("jstring.Inspector") as inspector:
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                corpus.verified(SUITE)
            inspector.assert_not_called()

    def test_partial_evidence_and_errors_remain_distinct(self):
        view = Mock()
        view.at.side_effect = [
            {"facts": {"reachability": {"complete": False, "mayReach": False}}},
            {"facts": {"reachability": {"complete": True, "mayReach": False}}},
            RuntimeError("query failed"),
        ]
        unknown, excluded, error = [corpus.observe(view, 0, 1) for _ in range(3)]
        self.assertEqual(corpus.any_unreachable([unknown]), "unknown")
        self.assertEqual(corpus.any_unreachable([unknown, excluded]), "unreachable")
        self.assertEqual(corpus.any_unreachable([excluded, error]), "error")
        self.assertEqual(corpus.any_unreachable([]), "unscored")
