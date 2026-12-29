"""Local-write evidence on classroom examples and the opt-in SARD #111 trial."""
from contextlib import redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tree_sitter import Parser

from evaluation.cwe import store_trial as trial
from tests.cwe_reports import assert_report
from evaluation.cwe.suite import Member, SuiteCase
from jstring.languages import grammar


def site(raw, text, tag="initializer"):
    lo = raw.index(text.encode())
    return lo, lo + len(text.split()[0].encode()), tag


class StoreTrialTests(unittest.TestCase):
    def test_adjacent_return_or_copy_only(self):
        def decision(body):
            raw = ("package demo; /* 分数 */ class A { int x; int f(int n) { " + body + " }}").encode()
            row, = trial._predict(raw, [site(raw, "x = 1")])
            return row[3:5]

        for body in ("int x = 1; /* copy */ return x;", "int x = 1; int y = x; return y;",
                     "int y; int x = 1; y = x; return y;"):
            with self.subTest(body=body):
                self.assertEqual(decision(body), ("possibleRead", True))
        for body in ("int x = 1; if (n > 0) return x; return 0;",
                     "int x = 1; if (n > 0) x = 2; return x;",
                     "try { int x = 1; return x; } finally { }",
                     "int x = 1; try { return x; } finally { }",
                     "int x = 1; n = x; return n;", "int x = 1; return show(x);",
                     "int x = 1; return x + 1;", "int x = 1; x = x; return x;",
                     "int x = 1, y = 0; return x;"):
            with self.subTest(body=body):
                self.assertEqual(decision(body), ("possibleRead", False))
        self.assertEqual(decision("int x = 1; return this.x;"), ("noModeledRead", False))
        self.assertEqual(decision("int x = 1; x = 2; return x;"), ("noModeledRead", False))
        self.assertEqual(decision("return 0; int x = 1; return x;"), ("unreachable", False))

    def test_evidence_only_requires_a_direct_read_on_each_path(self):
        def proof(body):
            raw = ("package demo; class A { int x; int f(boolean flag, int n) { " + body + " }}").encode()
            row, = trial._predict(raw, [site(raw, "x =")])
            return row[4:]

        for body in ("int x = 1; int y; int z = 2; return x;",
                     "int x = 1; return x + 1;",
                     "String x = \"cat\"; return x.length();",
                     "String x = \"cat\"; x.length(); return 1;",
                     "int x = 1; if (flag) { return x; } else { int y = x; return y; }"):
            with self.subTest(body=body):
                self.assertEqual(proof(body), (False, True))
        for body in ("int x = 1; if (flag) return x; else return 0;",
                     "int x = 1; if (choose()) return x; else return x;",
                     "int x = 1; if (flag && n > 0) return x; else return x;",
                     "int x = 1; if (flag) return x; else { x = 2; return x; }",
                     "int x = 1; int y = choose(); return x;",
                     "int x = 1; return show(x);", "int x = 1; n = x; return n;",
                     "String x = \"cat\"; return show(x.length());",
                     "int x = 1; return this.x;", "int x = 1; x = 2; return x;",
                     "while (flag) { int x = 1; return x; } return 0;",
                     "try { int x = 1; return x; } finally { }"):
            with self.subTest(body=body):
                self.assertEqual(proof(body), (False, False))

    def test_partial_or_ambiguous_facts_are_never_no_read_evidence(self):
        offset = dict(start=4, end=5)
        d = dict(id=0, slot=0, kind="assignment", byteOffset=offset, reachable=True, uses=[])
        f = dict(complete=True, selectedDefinitions=[0], definitions=[d], reachedUses=[], uses=[])
        self.assertEqual(trial._decision(f, offset), "noModeledRead")
        for fact in ({}, dict(f, complete=False), dict(f, complete=1)):
            self.assertEqual(trial._decision(fact, offset), "incomplete")
        for updates in (dict(selectedDefinitions=[]), dict(selectedDefinitions=[0, 1]),
                        dict(definitions=[dict(d, reachable=None)]), dict(definitions=[dict(d, uses=None)]),
                        dict(definitions=[dict(d, kind="uninitialized")]), dict(reachedUses=None),
                        dict(definitions=[d, dict(slot=0, kind="parameter")]), dict(uses=None),
                        dict(uses=[{}]), dict(uses=[dict(definitions=[0])]),
                        dict(definitions=[None]), dict(definitions=[dict(d, byteOffset={})])):
            self.assertEqual(trial._decision(dict(f, **updates), offset), "unmodeled")

    def test_one_vote_per_scenario_and_preexisting_misses(self):
        raw = b"""package demo; class A {
            int bad(int n) { int a = 1; if (n > 0) return a; return 0; }
            int good1() { int b = 2; return b; }
            int good2() { int c = 3; c = 4; return c; }
            int good3() { return 0; }
        }"""
        empty = b"package demo; class B { int bad(){return 0;} int good1(){return 1;} }"
        selected = [(SuiteCase(i, 563, (Member(f"CWE563_Toy__score_0{i}.java", ()),)), [i])
                    for i in (1, 2)]
        parser = Parser(grammar("java"))
        roots = {i: parser.parse(src).root_node for i, src in enumerate((raw, empty), 1)}
        hits = [site(raw, s) for s in ("a = 1", "b = 2", "c = 3")] + [site(raw, "c = 4", "assignment")]
        report = trial._score(selected, roots, {1: trial._predict(raw, hits), 2: []})
        scores = report["overall"]
        self.assertEqual(report["lostPositiveCases"], [1])
        self.assertEqual(report["conservativeLostPositiveCases"], [])
        self.assertEqual((scores["syntax"]["badMiss"], scores["combined"]["badMiss"]), (1, 2))
        self.assertEqual(scores["syntax"]["good"], 4)
        self.assertEqual(scores["delta"], dict(sitesRemoved=3, reviewsRemoved=2, goodRemoved=1, lostPositives=1))
        self.assertEqual(scores["conservativeDelta"],
                         dict(sitesRemoved=2, reviewsRemoved=1, goodRemoved=1, lostPositives=0))

    def test_reject_unknown_zip_before_scan(self):
        path = Path(self.enterContext(TemporaryDirectory())) / "sample.zip"
        path.write_bytes(b"unexpected input")
        with patch.object(trial, "_scan") as scan, self.assertRaisesRegex(ValueError, "SHA-256"):
            trial.run(path, "ast-grep")
        scan.assert_not_called()

    @unittest.skipUnless(os.getenv("AST_GREP"), "set AST_GREP for real Java syntax matches")
    def test_same_name_and_scope_for_plain_assignments(self):
        raw = b"""package demo; class A { int field = 0;
          int bad(int n) {
            int x = 1, y;
            if (n > 0) y = 2; else { y = 3; }
            n = 4; field = 5; this.field = 6; x += 7;
            int z = (x = 8); { int field = 9; } field = 10;
            x = 11; return x;
          }
        }"""
        sources = {"F.java": raw, "G.java": raw.replace(b"bad", b"sum")}
        _, _, hits = trial._scan(os.environ["AST_GREP"], sources, trial.RULES, trial.TAGS)
        expected = [site(raw, "x = 1"), site(raw, "y = 2", "assignment"), site(raw, "y = 3", "assignment"),
                    site(raw, "z = ("), site(raw, "field = 9"),
                    site(raw, "x = 11", "assignment")]
        for f, src in sources.items():
            self.assertEqual(hits[f], expected)
            self.assertEqual({row[3:] for row in trial._predict(src, hits[f])}, {("incomplete", False, False)})

    @unittest.skipUnless(os.getenv("AST_GREP") and os.getenv("JULIET_JAVA_ZIP"),
                         "set AST_GREP and JULIET_JAVA_ZIP for SARD #111")
    def test_fixed_corpus_keeps_losses_visible(self):
        out = Path(self.enterContext(TemporaryDirectory())) / "results" / "store-trial.json"
        with redirect_stdout(StringIO()):
            trial.main(["--out", str(out)])
        report = json.loads(out.read_bytes())
        assert_report(self, report, "store-trial.json")
        scores = report["overall"]
        base = scores["syntax"]
        self.assertEqual((base["cases"], base["files"], base["pairedCases"]), (218, 250, 214))
        self.assertEqual((base["bad"], base["good"], base["badMiss"]), (214, 494, 62))
        self.assertEqual(base["sites"], sum(report["byDecision"].values()))
        self.assertEqual(base["sites"], sum(report["byRule"].values()))
        self.assertEqual(scores["delta"]["lostPositives"], len(report["lostPositiveCases"]))
        self.assertEqual(scores["combined"]["badMiss"] - base["badMiss"], 24)
        self.assertEqual(scores["delta"]["goodRemoved"], 388)
        self.assertEqual(scores["conservative"], base)
        self.assertEqual(scores["evidenceOnly"], base)
        self.assertEqual(report["evidenceOnlyLostPositiveCases"], [])
