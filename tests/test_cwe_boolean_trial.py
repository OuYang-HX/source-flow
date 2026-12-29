"""Offline alignment, paired scoring and opt-in Juliet Java reproduction."""
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tree_sitter import Parser

from evaluation.cwe import boolean_trial as trial, juliet
from tests.cwe_reports import assert_report
from jstring.symbols import Symbols
from evaluation.cwe.suite import Member, SuiteCase
from jstring.languages import grammar


RAW = """package demo;
/* 判断 */ class Test {
  void bad() { boolean x = false; if (x) {} }
  void good1(boolean input) { if (input) {} if ( true ) {} }
}""".replace("\n", "\r\n").encode()
ROOT = Parser(grammar("java")).parse(RAW).root_node
HITS = [(RAW.index(test), RAW.index(test) + len(test), "if-condition")
        for test in (b"(x)", b"(input)", b"( true )")]
CASE = SuiteCase(1, 570, (Member("CWE570_Toy__flag_01.java", ()),))


class BooleanTrialTests(unittest.TestCase):
    def test_same_expression_bytes_before_joining_labels(self):
        rows = trial._predict(RAW, ROOT, HITS)
        self.assertEqual([RAW[r["start"]:r["end"]] for r in rows], [b"x", b"input", b"true"])
        self.assertEqual([r["syntax"] for r in rows], ["unknown", "unknown", "true"])
        self.assertEqual([r["combined"] for r in rows], ["false", "unknown", "true"])
        neutral = RAW.replace(b"Test", b"Demo").replace(b"bad", b"one").replace(b"good1", b"other")
        root = Parser(grammar("java")).parse(neutral).root_node
        self.assertEqual(trial._predict(neutral, root, HITS), rows)
        with self.assertRaises(ValueError):
            trial._pair(CASE, root, rows)
        pair = trial._pair(CASE, ROOT, rows)
        self.assertEqual((pair["bad"], pair["good"]), (rows[0], rows[1:]))

    def test_dropped_duplicate_shifted_and_mismatched_offsets(self):
        lo, hi, tag = HITS[0]
        for hits in (HITS[1:], HITS + HITS[:1], [(lo + 1, hi - 1, tag), *HITS[1:]]):
            with self.assertRaises(ValueError):
                trial._predict(RAW, ROOT, hits)
        with patch.object(trial.Inspector, "at_many", return_value=[{"byteOffset": {}}]):
            with self.assertRaisesRegex(ValueError, "offset"):
                trial._predict(RAW, ROOT, HITS)

    def test_wrong_direction_misses_and_multi_guard_controls(self):
        pairs = [
            dict(case=1, expected="false", bad=dict(syntax="unknown", combined="true"),
                 good=[dict(syntax="unknown", combined=v) for v in ("true", "false")]),
            dict(case=2, expected="true", bad=dict(syntax="true", combined="unknown"),
                 good=[dict(syntax="unknown", combined="unknown")]),
        ]
        result = trial._score(pairs)
        self.assertEqual(result["sites"], 5)
        combined = result["combined"]
        self.assertEqual((combined["badHit"], combined["badWrong"], combined["badUnknown"]), (0, 1, 1))
        self.assertEqual((combined["goodHit"], combined["goodHitSites"]), (1, 2))
        self.assertEqual(result["delta"], dict(added=0, lost=1, goodHitChange=1))

    def test_reject_unknown_zip_before_scan(self):
        path = Path(self.enterContext(TemporaryDirectory())) / "other.zip"
        path.write_bytes(b"wrong input")
        with patch.object(trial, "_scan") as scan, self.assertRaisesRegex(ValueError, "SHA-256"):
            trial.run(path, "ast-grep")
        scan.assert_not_called()

    @unittest.skipUnless(os.getenv("AST_GREP") and os.getenv("JULIET_JAVA_ZIP"),
                         "set AST_GREP and JULIET_JAVA_ZIP for SARD #111")
    def test_pinned_inventory_and_reproducible_cli(self):
        out = Path(self.enterContext(TemporaryDirectory())) / "results" / "boolean-trial.json"
        with redirect_stdout(StringIO()):
            trial.main(["--out", str(out)])
            first = out.read_bytes()
            trial.main(["--out", str(out)])
        self.assertEqual(first, out.read_bytes())
        report = json.loads(first)
        assert_report(self, report, "boolean-trial.json")
        with patch.object(Symbols, "primitive_literal", lambda *args: None), redirect_stdout(StringIO()):
            trial.main(["--out", str(out)])
        assert_report(self, json.loads(out.read_bytes()), "boolean-before.json")
        self.assertEqual(report["dataset"]["archive_sha256"], juliet.SHA256)
        self.assertEqual(report["ruleSha256"], sha256(trial.RULES).hexdigest())
        ledger = json.dumps(report["decisions"], sort_keys=True, separators=(",", ":")).encode()
        self.assertEqual(report["ledgerSha256"], sha256(ledger).hexdigest())
        self.assertEqual(set(report["byCwe"]), {"570", "571"})
        self.assertEqual(report["overall"]["sites"], 70)
        for scores in report["byCwe"].values():
            self.assertEqual((scores["pairedCases"], scores["sites"]), (16, 35))
            self.assertEqual(scores["syntax"]["badHit"], 1)
            for name in ("syntax", "combined"):
                row = scores[name]
                self.assertEqual(row["badHit"] + row["badWrong"] + row["badUnknown"], 16)
                self.assertLessEqual(row["goodHit"], row["goodHitSites"])
                self.assertEqual(row["good"], 16)
