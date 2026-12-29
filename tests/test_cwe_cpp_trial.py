"""Offline checks and opt-in replay of the three C++ lessons."""
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from evaluation.cwe import cpp_trial as trial
from tests.cwe_reports import assert_report
from evaluation.cwe.suite import Member, SuiteCase


FUNCTIONS = ("void bad() {\r\n  check();\r\n  throw std::exception();\r\n}",
             "void good1() { first(); second(); }", "void good2() { third(); }",
             "void good() { good1(); good2(); }")
SOURCE = ("// 字节\r\n" + "\r\n".join(FUNCTIONS)).encode()


def row(text, tag="edu-cpp-397-throw-exception"):
    lo = SOURCE.index(text.encode())
    return dict(file=".\\F.cpp", language="Cpp", severity="info", ruleId=tag, text=text,
                range={"byteOffset": {"start": lo, "end": lo + len(text.encode())}})


MARKERS = [row(fn, "trial-function") for fn in FUNCTIONS]


def read(rows):
    stream = b"\n".join(json.dumps(record).encode() for record in rows)
    roots, hits = trial._read(stream, {"F.cpp": SOURCE})
    return *roots["F.cpp"], hits["F.cpp"]


class CppTrialTests(unittest.TestCase):
    def test_frozen_rules_and_preflight_before_opening_zip(self):
        self.assertEqual(sha256(trial._profile()).hexdigest(), trial.RULE_SHA256)
        path = Path(self.enterContext(TemporaryDirectory())) / "other.zip"
        path.write_bytes(b"other")
        with patch("evaluation.cwe.native_suite.ZipFile") as archive, self.assertRaisesRegex(ValueError, "SHA-256"):
            trial.run(path, "ast-grep")
        archive.assert_not_called()

    def test_zero_hits_require_all_function_spans_and_valid_bytes(self):
        self.assertEqual(read(MARKERS)[2], [])
        hit = row("check();")
        for rows in (MARKERS[:-1], MARKERS * 2, MARKERS + [hit, hit],
                     MARKERS + [dict(hit, text="other")], MARKERS + [dict(hit, ruleId="unknown")]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                read(rows)

    def test_count_scenarios_once_and_flaw_lines_separately(self):
        rows = [*MARKERS, row("check();"), row("first();"), row("second();"),
                row("third();", "edu-cpp-396-catch-exception"), row("good1();")]
        root, functions, sites = read(reversed(rows))
        self.assertEqual(sites, read(rows)[2])

        def grade(line, entries=functions):
            case = SuiteCase(1, 397, (Member("lesson.cpp", (line,)),))
            return trial._grade(case, root, entries, sites)

        counts = grade(4)
        self.assertEqual((counts["bad"], counts["good"], counts["badHit"], counts["goodHit"]), (1, 2, 1, 1))
        self.assertEqual((counts["goodSites"], counts["otherCweSites"], counts["outsideSites"]), (2, 1, 1))
        self.assertEqual((counts["flawLinesHit"], grade(3)["flawLinesHit"]), (0, 1))
        with self.assertRaisesRegex(ValueError, "flaw outside"):
            grade(6)
        unpaired = grade(4, [fn for fn in functions if fn.text.startswith(b"void bad")])
        self.assertEqual((unpaired["unpairedCases"], unpaired["unpairedSites"]), (1, 1))
        self.assertEqual((unpaired["bad"], unpaired["good"], unpaired["flawLines"]), (0, 0, 0))

    @unittest.skipUnless(os.getenv("AST_GREP"), "set AST_GREP for real C++ rules")
    def test_each_frozen_rule_still_hits_its_own_classroom_example(self):
        pairs, _ = trial.load_pairs()
        sources, expected = {}, {}
        for tag in trial.TAGS:
            pair = pairs[tag]
            for text, positive in ((pair.positive, True), (pair.negative, False)):
                name = f"F{len(sources)}.cpp"
                sources[name] = text.encode()
                if positive:
                    lo = sources[name].index(pair.focus.encode())
                    expected[name] = [(lo, lo + len(pair.focus.encode()), tag)]
                else:
                    expected[name] = []
        _, _, sites = trial._scan(os.environ["AST_GREP"], sources, trial._profile())
        self.assertEqual(sites, expected)

    @unittest.skipUnless(os.getenv("AST_GREP") and os.getenv("JULIET_CC_ZIP"),
                         "set AST_GREP and JULIET_CC_ZIP for SARD #112")
    def test_pinned_transfer_including_parser_recovery(self):
        out = Path(self.enterContext(TemporaryDirectory())) / "results" / "trial.json"
        with redirect_stdout(StringIO()):
            trial.main(["--out", str(out)])
        report = json.loads(out.read_bytes())
        assert_report(self, report, "cpp-trial.json")
        self.assertEqual(report["dataset"]["archive_sha256"], trial.SHA256)
        self.assertEqual(report["unpaired"], [])
        self.assertEqual([(r["case"], r["cwe"]) for r in report["parseErrors"]], [(39077, 397)])
        for key, bad, good in (("390", 18, 31), ("396", 54, 93), ("397", 20, 33)):
            row = report["byCwe"][key]
            self.assertEqual((row["pairedCases"], row["flawLines"], row["good"]), (bad, bad, good))
        for key, bad, good in (("overall", 92, 157), ("clean", 91, 156)):
            row = report[key]
            self.assertEqual((row["bad"], row["good"]), (bad, good))
            self.assertEqual((row["sites"], row["badHit"], row["goodHit"], row["flawLinesHit"]), (0, 0, 0, 0))
