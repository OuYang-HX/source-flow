"""Offline checks of the Java syntax trial and an opt-in pinned corpus run."""
from collections import Counter
from contextlib import contextmanager, redirect_stdout
from dataclasses import replace
from hashlib import sha256
from io import StringIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from evaluation.cwe import juliet, suite, syntax_checks, syntax_trial as trial
from tests.cwe_reports import assert_report
from evaluation.cwe.suite import Member, SuiteCase


DATA = """package demo;
/* 字节 */ class Demo {
  int field;
  void bad() { int a = 1; int b = 2; }
  void good1() { int c = 3; }
  void good2() { int d = 4; }
  void good() { good1(); good2(); }
}
""".replace("\n", "\r\n").encode()
TAGS = {"first": 570, "second": 570, "other": 571}
CASE = SuiteCase(1, 570, (Member("CWE570_Toy__flag_01.java", ()),))


def row(tag, text, raw=DATA):
    lo = raw.index(text.encode())
    return dict(file=".\\F.java", language="Java", severity="info", ruleId=tag, text=text,
                range={"byteOffset": {"start": lo, "end": lo + len(text.encode())}})


def read(*rows, raw=DATA):
    stream = b"\n".join(json.dumps(r).encode() for r in rows)
    roots, sites = trial._read(stream, {"F.java": raw}, TAGS)
    return (roots["F.java"],), (sites["F.java"],)


MARKER = row("trial-package", "package demo;")


class SyntaxTrialTests(unittest.TestCase):
    def test_require_exact_package_and_unique_known_hits_on_original_bytes(self):
        hit = row("first", "int a = 1;")
        for records in ([], [hit], [MARKER, MARKER], [row("trial-package", "demo")],
                        [MARKER, hit, hit], [MARKER, dict(hit, text="int b = 2;")],
                        [MARKER, dict(hit, language="C")], [MARKER, dict(hit, ruleId="unknown")],
                        [MARKER, dict(hit, file="A.java")], [MARKER, dict(hit, severity="error")]):
            with self.subTest(records=records), self.assertRaises(ValueError):
                read(*records)
        with self.assertRaises(ValueError):
            read(MARKER, raw=DATA + b"{")
        roots, hits = read(MARKER)
        counts, _ = trial._grade(CASE, roots, hits, TAGS)
        self.assertEqual((counts["bad"], counts["good"], counts["sites"]), (1, 2, 0))
        self.assertEqual(trial._summary(counts)["badHitRate"], 0)

    def test_same_category_only_and_one_vote_per_scenario(self):
        rows = [MARKER, row("first", "int a = 1;"), row("second", "int a = 1;"),
                row("first", "int b = 2;"), row("first", "void good1() { int c = 3; }"),
                row("other", "int d = 4;"), row("first", "int field;"), row("first", "good1();")]
        roots, hits = read(*reversed(rows))
        self.assertEqual(hits, read(*rows)[1])
        counts, by_name = trial._grade(CASE, roots, hits, TAGS)
        self.assertEqual(by_name, {"bad": 3, "good1": 1, "good2": 0})
        self.assertEqual(trial._summary(counts), {
            "cases": 1, "files": 1, "pairedCases": 1, "unpairedCases": 0,
            "sites": 7, "otherCweSites": 1, "outsideSites": 2, "unpairedSites": 0,
            "badSites": 3, "goodSites": 1, "bad": 1, "good": 2, "badHit": 1, "goodHit": 1,
            "badOnlyCases": 0, "badHitRate": 1.0, "goodHitRate": 0.5,
        })
        relabeled = replace(CASE, files=(replace(CASE.files[0], lines=(4, 5)),))
        self.assertEqual(trial._grade(relabeled, roots, hits, TAGS), (counts, by_name))

    def test_cross_file_helpers_and_unpaired_cases(self):
        data = b"package demo; class Helper { void badSource() { int v = 5; } }"
        other, more = read(MARKER, row("first", "int v = 5;", data), raw=data)
        roots, hits = read(MARKER, row("first", "int b = 2;"))
        case = replace(CASE, files=tuple(Member(f"CWE570_Toy__flag_52{x}.java", ()) for x in "ba"))
        counts, matched = trial._grade(case, other + roots, more + hits, TAGS)
        self.assertEqual((counts["files"], counts["badHit"], matched["bad"]), (2, 1, 2))
        self.assertEqual(counts["badOnlyCases"], 1)

        for raw in (DATA.replace(b"bad", b"foo"), DATA.replace(b"good", b"test")):
            roots, hits = read(MARKER, row("first", "int a = 1;", raw), row("first", "int c = 3;", raw),
                               raw=raw)
            counts, _ = trial._grade(CASE, roots, hits, TAGS)
            self.assertEqual((counts["unpairedCases"], counts["unpairedSites"]), (1, 1))
            self.assertEqual((counts["bad"], counts["good"]), (0, 0))
            self.assertEqual(counts["badOnlyCases"], 0)
            self.assertIsNone(trial._summary(counts)["badHitRate"])
            self.assertIsNone(trial._summary(counts)["goodHitRate"])

    def test_reject_other_inputs_before_scanning(self):
        path = Path(self.enterContext(TemporaryDirectory())) / "other.zip"
        path.write_bytes(b"not Juliet")
        with patch.object(trial, "_scan") as scan, self.assertRaisesRegex(ValueError, "SHA-256"):
            trial.run(path, "ast-grep")
        scan.assert_not_called()

    @unittest.skipUnless(os.getenv("AST_GREP") and os.getenv("JULIET_JAVA_ZIP"),
                         "set AST_GREP and JULIET_JAVA_ZIP for SARD #111")
    def test_complete_overlap_from_current_java_packs(self):
        pairs, packs = syntax_checks.load_pairs()
        java = [p for p in pairs.values() if p.language == "Java"]
        cwes = {p.cwe for p in java}
        expected, files = Counter(), Counter()

        @contextmanager
        def indexed(path):
            with suite.open_suite(path) as (archive, cases, meta):
                for case in cases:
                    if case.cwe in cwes:
                        expected[str(case.cwe)] += 1
                        files[str(case.cwe)] += len(case.files)
                yield archive, cases, meta

        out = Path(self.enterContext(TemporaryDirectory())) / "results" / "trial.json"
        with patch.object(trial, "open_suite", indexed), redirect_stdout(StringIO()):
            trial.main(["--out", str(out)])
        report = json.loads(out.read_bytes())
        assert_report(self, report, "syntax-trial.json")
        with redirect_stdout(StringIO()):
            trial.main(["--initial", "--out", str(out)])
        assert_report(self, json.loads(out.read_bytes()), "syntax-initial.json")
        self.assertEqual(report["dataset"]["archive_sha256"], juliet.SHA256)
        self.assertEqual(report["javaRules"], len(java))
        self.assertEqual(report["javaCWEs"], sorted(cwes))
        raw = ("\n---\n".join(packs["Java"]) + "\n").encode()
        self.assertEqual(report["ruleSha256"], sha256(raw).hexdigest())
        self.assertEqual(report["overlapCWEs"], len(expected))
        self.assertEqual(report["byCwe"].keys(), expected.keys())
        self.assertEqual(report["overall"]["cases"], sum(expected.values()))
        self.assertEqual(report["overall"]["files"], sum(files.values()))
        self.assertEqual(report["pairedCWEs"], sum(r["pairedCases"] > 0 for r in report["byCwe"].values()))
        for key, row in report["byCwe"].items():
            self.assertEqual((row["cases"], row["files"]), (expected[key], files[key]))
            self.assertEqual(row["pairedCases"] + row["unpairedCases"], row["cases"])
            self.assertEqual(row["bad"], row["pairedCases"])
            self.assertGreaterEqual(row["good"], row["pairedCases"])
            self.assertLessEqual(row["badOnlyCases"], row["badHit"])
            self.assertEqual(row["sites"], row["otherCweSites"] + row["outsideSites"] +
                             row["unpairedSites"] + row["badSites"] + row["goodSites"])
        for field, value in report["overall"].items():
            if not field.endswith("Rate"):
                self.assertEqual(value, sum(row[field] for row in report["byCwe"].values()))
