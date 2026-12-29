"""Offline checks for C condition alignment and optional SARD #112 replay."""
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from evaluation.cwe import c_boolean_trial as trial
from tests.cwe_reports import assert_report
from evaluation.cwe.suite import Member, SuiteCase


RAW = """/* 判断 true */
void Sample_bad(void) { if (2 == 3) {} }
static void good1(int input) { if (input) {} if (0) {} if ( 17 ) {} }
""".replace("\n", "\r\n").encode()
CASE = SuiteCase(1, 570, (Member("Sample.c", (2,)),))


def _hit(test):
    branch = b"if (" + test + b") {}"
    lo = RAW.index(branch)
    return dict(language="C", file="STDIN", text=branch.decode(),
                range={"byteOffset": dict(start=lo, end=lo + len(branch))})


HITS = [_hit(test) for test in (b"2 == 3", b"input", b"0", b" 17 ")]


def _stream(hits):
    return b"\n".join(json.dumps(hit).encode() for hit in hits)


class CBooleanTrialTests(unittest.TestCase):
    def test_original_offsets_blind_predictions_and_control_scoring(self):
        stream = _stream(HITS[::-1])
        root, rows = trial._predict(RAW, stream)
        self.assertEqual([RAW[r["start"]:r["end"]] for r in rows], [b"2 == 3", b"input", b"0", b"17"])
        self.assertEqual([r["syntax"] for r in rows], ["unknown", "unknown", "false", "true"])
        self.assertEqual([r["combined"] for r in rows], ["false", "unknown", "false", "true"])
        neutral = RAW.replace(b"bad", b"one").replace(b"good1", b"other").replace(b"true", b"none")
        renamed, guesses = trial._predict(neutral, stream)
        self.assertEqual(guesses, rows)
        with self.assertRaises(ValueError):
            trial._pair(CASE, renamed, guesses)
        with self.assertRaises(ValueError):
            trial._pair(SuiteCase(1, 570, (Member("Sample.c", (3,)),)), root, rows)
        pair = trial._pair(CASE, root, rows)
        self.assertEqual(pair["bad"]["line"], 2)
        self.assertEqual(pair["sourceSha256"], sha256(RAW).hexdigest())
        self.assertEqual(len(pair["good"]), 3)
        scores = trial._score([pair])
        self.assertEqual(scores["delta"], dict(added=1, lost=0, goodHitChange=0))
        self.assertEqual((scores["combined"]["goodHit"], scores["combined"]["goodHitSites"]), (1, 2))

    def test_only_complete_booleans_or_integers_can_add(self):
        zero = dict(complete=True, kind="integer", value=0)
        yes = dict(complete=True, kind="boolean", value=True)

        def decision(state, value):
            return trial._decide("unknown", dict(state=trial._truth(state), value=trial._truth(value)))["combined"]

        self.assertEqual(decision(zero, {}), "false")
        self.assertEqual(decision({}, dict(zero, value=-3)), "true")
        self.assertEqual(decision(yes, dict(zero, value=2)), "true")
        self.assertEqual(decision(yes, zero), "unknown")
        for bad in (dict(zero, complete=1), dict(zero, complete=False), dict(zero, value=False),
                    dict(zero, value="0"), dict(zero, value=0.0), dict(zero, kind="finite", value=[0]),
                    dict(yes, value=1), dict(yes, complete=False)):
            self.assertEqual(decision(bad, {}), "unknown")

    def test_dropped_duplicate_shifted_and_incomplete_results(self):
        for hits in ([], HITS[1:], HITS + HITS[:1], [dict(HITS[0], text="stale"), *HITS[1:]]):
            with self.assertRaises(ValueError):
                trial._predict(RAW, _stream(hits))
        for answers in ([], [{"byteOffset": dict(start=0, end=1)}]):
            with patch.object(trial.Inspector, "at_many", return_value=answers), self.assertRaises(ValueError):
                trial._predict(RAW, _stream(HITS))

    def test_pin_precedes_zip_and_scan(self):
        path = Path(self.enterContext(TemporaryDirectory())) / "other.zip"
        path.write_bytes(b"other input")
        with patch("evaluation.cwe.native_suite.ZipFile") as archive, patch.object(trial, "_scan") as scan:
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                trial.run(path, "ast-grep")
        archive.assert_not_called()
        scan.assert_not_called()

    @unittest.skipUnless(os.getenv("AST_GREP") and os.getenv("JULIET_CC_ZIP"),
                         "set AST_GREP and JULIET_CC_ZIP for SARD #112")
    def test_pinned_inventory_and_reproducible_cli(self):
        out = Path(self.enterContext(TemporaryDirectory())) / "results" / "c-boolean-trial.json"
        with redirect_stdout(StringIO()):
            trial.main(["--out", str(out)])
            first = out.read_bytes()
            trial.main(["--out", str(out)])
        self.assertEqual(first, out.read_bytes())
        report = json.loads(first)
        assert_report(self, report, "c-boolean-trial.json")
        self.assertEqual(report["dataset"]["archive_sha256"], trial.SHA256)
        self.assertEqual(report["dataset"]["manifest_testcases"], 64_123)
        self.assertEqual(report["ruleSha256"], sha256(trial.RULES).hexdigest())
        ledger = json.dumps(report["decisions"], sort_keys=True, separators=(",", ":")).encode()
        self.assertEqual(report["ledgerSha256"], sha256(ledger).hexdigest())
        self.assertEqual(report["overall"]["sites"], 68)
        self.assertEqual([p["case"] for p in report["decisions"]], list(range(46803, 46835)))
        for pair in report["decisions"]:
            self.assertEqual(pair["manifestLine"], pair["bad"]["line"])
            self.assertEqual(pair["expected"], {570: "false", 571: "true"}[pair["cwe"]])
        self.assertEqual(set(report["byCwe"]), {"570", "571"})
        for scores in report["byCwe"].values():
            self.assertEqual((scores["pairedCases"], scores["sites"]), (16, 34))
            self.assertEqual(scores["syntax"]["badHit"], 1)
            for name in ("syntax", "combined"):
                row = scores[name]
                self.assertEqual(row["badHit"] + row["badWrong"] + row["badUnknown"], 16)
                self.assertLessEqual(row["goodHit"], row["goodHitSites"])
                self.assertEqual(row["good"], 16)
