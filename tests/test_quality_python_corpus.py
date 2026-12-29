"""Offline tests of the W0101 comparison, using independent in-memory snippets."""

import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from evaluation.quality import python_corpus as corpus


SOURCE = b"def pick(v):\n    return v\n    x = 7  # [unreachable]\n"
EXPECTED = b"unreachable:3:4:3:9:pick:Unreachable code:HIGH\n"


class PythonCorpusTests(unittest.TestCase):
    def test_verify_both_files_before_use(self):
        for name in (corpus.SOURCE, corpus.EXPECTED):
            with self.subTest(name=name), patch.object(Path, "read_bytes", return_value=b"edited"):
                with self.assertRaisesRegex(ValueError, "SHA-256"):
                    corpus.read_verified(Path("."), name)

    def test_syntax_enumeration_does_not_depend_on_warning_text(self):
        code = (
            "flag = True\n"
            "class Panel:\n"
            "    title = 'ok'\n"
            "    def show(self):\n"
            "        'title'\n"
            "        if flag:\n"
            "            x = '猫'  # [unreachable]\n"
            "        return '# [unreachable]'  # 普通注释\n"
        ).encode()
        masked, sites, annotations = corpus.candidates(code)
        self.assertEqual(annotations, [7])
        self.assertEqual(len(masked), len(code))
        self.assertEqual(sites, corpus.candidates(masked)[1])
        self.assertEqual(len(sites), 2)
        start, end = sites[7, 12, 21]
        self.assertEqual(masked[start:end], "x = '猫'".encode())
        self.assertEqual(masked.count(b"# [unreachable]"), 1)
        self.assertIn(b"'# [unreachable]'", masked)

    def test_reject_oracle_drift_instead_of_dropping_positions(self):
        for expected in (
            b"", EXPECTED * 2, EXPECTED.replace(b":3:", b":2:"),
            EXPECTED.replace(b":9:", b":8:"), EXPECTED.replace(b"unreachable", b"other"),
        ):
            with self.subTest(expected=expected), self.assertRaises(ValueError):
                corpus.evaluate(SOURCE, expected, inventory=True)

    def test_inventory_preserves_all_rows_without_querying(self):
        with patch("jstring.Inspector") as inspector:
            plan = corpus.evaluate(SOURCE, EXPECTED, inventory=True)
            inspector.assert_not_called()
        self.assertEqual([row["line"] for row in plan["rows"]], [2, 3])
        for group in ("warning", "silent"):
            self.assertEqual(plan["counts"][group]["untested"], 1)
        report = corpus.evaluate(SOURCE, EXPECTED)
        self.assertEqual(plan["maskedSha256"], report["maskedSha256"])
        self.assertEqual(report["counts"]["silent"]["may-reach"], 1)
        self.assertEqual(report["counts"]["warning"]["unreachable"], 1)
        self.assertEqual(report["rows"][1]["confidence"], "HIGH")

    def test_incomplete_and_failed_queries_cannot_count_as_decisions(self):
        with patch("jstring.Inspector") as inspector:
            inspector.return_value.at.side_effect = [
                RuntimeError("query failed"),
                {"facts": {"reachability": {"complete": False, "mayReach": False,
                                            "reasons": ["unsupported"]}}},
            ]
            report = corpus.evaluate(SOURCE, EXPECTED)
        self.assertEqual(report["counts"]["silent"]["error"], 1)
        self.assertEqual(report["counts"]["warning"]["unknown"], 1)
        self.assertEqual(report["rows"][1]["reasons"], ["unsupported"])
        malformed = Mock()
        malformed.at.return_value = {"facts": {"reachability": {"complete": True, "mayReach": 0}}}
        self.assertEqual(corpus.observe(malformed, 1, 2)[0], "error")
