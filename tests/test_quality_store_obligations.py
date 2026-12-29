"""Population and fail-closed decisions for the diagnostic read experiment."""
from hashlib import sha256
import unittest

from tree_sitter import Parser

from evaluation.cwe import store_trial
from evaluation.cwe.suite import Member, SuiteCase
from evaluation.quality import store_obligations as trial
from jstring.languages import grammar


class StoreObligationTests(unittest.TestCase):
    def test_must_requires_one_complete_definition_with_a_first_read(self):
        self.assertEqual(sha256(store_trial.RULES).hexdigest(), trial.RULE_DIGEST)
        pos = dict(start=13, end=17)
        row = dict(id=2, kind="assignment", byteOffset=pos, status="must", reasons=[],
                   firstUses=[4, 8], stops=[])
        fact = dict(complete=True, selectedDefinitions=[2], definitions=[row], reasons=[], status="must")
        self.assertEqual(trial._status("possibleRead", fact, pos), "must")
        for action in ("noModeledRead", "unreachable", "incomplete", "unmodeled"):
            self.assertEqual(trial._status(action, fact, pos), "ineligible")
        for patch in (dict(complete=1), dict(reasons=["unknown"]), dict(selectedDefinitions=[True]),
                      dict(selectedDefinitions=[]), dict(definitions=[None]), dict(status="never"),
                      dict(selectedDefinitions=[2, 3])):
            self.assertEqual(trial._status("possibleRead", dict(fact, **patch), pos), "unknown")
        for patch in (dict(firstUses=[]), dict(firstUses=[True]), dict(stops=[{"kind": "exit"}]),
                      dict(reasons=["unknown"]), dict(id=3), dict(status="may"), dict(byteOffset={}),
                      dict(kind="parameter"), dict(stops=None)):
            item = dict(fact, definitions=[dict(row, **patch)])
            self.assertEqual(trial._status("possibleRead", item, pos), "unknown")

    def test_population_includes_missing_and_lost_hits(self):
        raw = b"""class View {
          int bad(){ int x = 1; return x; }
          int good1(boolean b){ int y = 3; if(b) return y; return 0; }
          int good2(){ int z = 4; z = 2; return z; }
        }"""
        empty = b"class Plain { int bad(){return 0;} int good1(){return 1;} }"
        sites = [(i, i + 1, "initializer") for i in (raw.index(n) for n in (b"x =", b"y =", b"z ="))]
        predictions = trial._predict(raw, store_trial._predict(raw, sites))
        self.assertEqual([p[3] for p in predictions], ["must", "may", "ineligible"])
        parser = Parser(grammar("java"))
        selected = [(SuiteCase(i, 563, (Member(f"CWE563_Toy__score_0{i}.java", ()),)), [i])
                    for i in (1, 2)]
        roots = {i: parser.parse(src).root_node for i, src in enumerate((raw, empty), 1)}
        report = trial._score(selected, roots, {1: predictions, 2: []})
        self.assertEqual(report["lostPositiveCases"], [1])
        self.assertEqual(report["obligations"]["badMiss"], 2)
        self.assertEqual(report["obligations"]["goodHit"], 2)
        self.assertEqual(report["obligations"]["good"], 3)
        self.assertEqual(report["obligations"]["sites"], 2)
        self.assertEqual(trial._predict(b"", []), [])
