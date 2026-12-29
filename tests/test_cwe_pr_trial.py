"""Offline PR workload checks on unexecuted synthetic Java."""
from contextlib import nullcontext
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tree_sitter import Parser

from evaluation.cwe import pr_trial as pr
from evaluation.cwe.suite import Member, SuiteCase
from jstring.languages import grammar


HEAD = """package demo;
// 多字节注释
abstract class A {
  A() {}
  abstract void declaration();
  native void nativeMethod();
  void first() { int x = 1; }
  void second() { int y = 2; }
  void third() { int z = 3; }
}
""".replace("\n", "\r\n").encode()
NAMES = [(HEAD.index(name), HEAD.index(name) + len(name)) for name in (b"first", b"second", b"third")]
ABSTRACT = b"abstract class A { abstract void declaration(); }"


class TrialTests(unittest.TestCase):
    def setUp(self):
        self.parser = Parser(grammar("java"))
        self.methods = pr._methods(self.parser, HEAD)

    def test_original_head_and_one_method_edit_with_real_review(self):
        self.assertEqual(list(self.methods), NAMES)
        with patch.object(pr, "review", wraps=pr.review) as review:
            counts, (target, rows) = pr._trial(self.parser, "F.java", 1, HEAD, self.methods, NAMES)
        before, after, _ = review.call_args.args
        self.assertEqual(after, {"F.java": HEAD})
        self.assertEqual(before["F.java"], HEAD.replace(b"second() {", b"second() {" + pr._LOCAL))
        self.assertEqual(review.call_args.kwargs["facts"], "symbols")
        self.assertEqual(target, NAMES[1])
        self.assertEqual([row[-1] for row in rows], [False, True, False])
        self.assertEqual(counts, {
            "editedCases": 1, "candidates": 3, "needsReview": 1, "missedEdits": 0,
            "extraKept": 0, "unresolved": 0, "unpaired": 0, "beforeOnly": 0,
        })

    def test_missing_duplicate_and_misaligned_method_names_fail(self):
        for hits in ([], NAMES[:-1], [*NAMES, NAMES[-1]], [(0, 7), *NAMES[1:]]):
            with self.subTest(hits=hits), self.assertRaisesRegex(ValueError, "disagree"):
                pr._trial(self.parser, "F.java", 1, HEAD, self.methods, hits)
        collision = HEAD.replace(b"int x", b"int __julietPrMarker")
        methods = pr._methods(self.parser, collision)
        with self.assertRaisesRegex(ValueError, "collision"):
            pr._trial(self.parser, "F.java", 1, collision, methods, list(methods))

    def test_unresolved_extras_and_missed_edits_count_independently(self):
        items = []
        for node, status in zip(self.methods.values(), ("unresolved", "unchanged", "unpaired"), strict=True):
            offset = {"start": node.start_byte, "end": node.end_byte}
            items.append(dict(after={"byteOffset": offset}, status=status, needsReview=status != "unchanged"))
        items.append({"before": {}, "status": "unpaired", "needsReview": True})
        result = {"items": items, "sourceErrors": [], "mappingLimited": []}
        with patch.object(pr, "review", return_value=result):
            counts, _ = pr._trial(self.parser, "F.java", 1, HEAD, self.methods, NAMES)
            self.assertEqual(counts, {
                "editedCases": 1, "candidates": 3, "needsReview": 2, "missedEdits": 1,
                "extraKept": 2, "unresolved": 1, "unpaired": 1, "beforeOnly": 1,
            })
            items.pop(0)
            with self.assertRaisesRegex(ValueError, "incomplete"):
                pr._trial(self.parser, "F.java", 1, HEAD, self.methods, NAMES)

    def test_fallback_missing_cases_and_batch_independent_ledger(self):
        fixtures = {"A.java": ABSTRACT, "B.java": HEAD}
        archive = unittest.mock.Mock(read=fixtures.__getitem__)
        cases = (
            SuiteCase(1, 111, (Member("A.java", ()), Member("B.java", (12,)))),
            SuiteCase(2, 111, (Member("A.java", ()),)),
            SuiteCase(3, 190, (Member("B.java", ()),)),
        )
        meta = {"manifest_testcases": 3, "cwes": 2}
        out = Path(self.enterContext(tempfile.TemporaryDirectory()))

        def scan(exe, sources):
            self.assertTrue(all(data == HEAD for data in sources.values()))
            return {file: NAMES for file in sources}

        with (patch.object(pr, "open_suite", side_effect=lambda _: nullcontext((archive, cases, meta))),
              patch.object(pr.shutil, "which", return_value="fake"),
              patch.object(pr.subprocess, "run", return_value=unittest.mock.Mock(stdout="ast-grep fake")),
              patch.object(pr, "_scan", side_effect=scan)):
            first = pr.run(out / "test.zip", "fake", out, 1)
            second = pr.run(out / "test.zip", "fake", out, 256)
        self.assertEqual(first["ledgerSha256"], second["ledgerSha256"])
        report = json.loads((out / "pr.json").read_bytes())
        self.assertEqual(report["noCandidateCaseNumbers"], [2])
        self.assertEqual(report["byCwe"]["111"]["caseFallbacks"], 2)
        self.assertEqual(report["byCwe"]["111"]["fileFallbacks"], 2)
        self.assertEqual(report["byCwe"]["190"]["editedCases"], 1)
        self.assertEqual(report["overall"]["candidates"], 6)
        self.assertEqual(report["overall"]["needsReview"], 2)

    @unittest.skipUnless(os.getenv("AST_GREP"), "set AST_GREP for the real Java method rule")
    def test_method_rule_matches_only_concrete_methods(self):
        hits = pr._scan(os.environ["AST_GREP"], {"F.java": HEAD, "A.java": ABSTRACT})
        self.assertEqual(hits, {"F.java": NAMES, "A.java": []})
