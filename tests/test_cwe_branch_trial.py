"""Fixed labels and byte alignment for the source-only branch comparison."""
from contextlib import redirect_stdout
from io import StringIO
from itertools import product
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from evaluation.cwe import branch_trial as trial
from tests.cwe_reports import assert_report
from jstring.languages import LANGUAGES


class BranchTrialTests(unittest.TestCase):
    def test_balanced_labels_precede_measurement(self):
        shapes = ("direct", "local", "copy", "overwrite")
        labels = ("true", "false", "unknown")
        for lang in LANGUAGES:
            with self.subTest(lang=lang):
                raw, expected = trial._corpus(lang)
                self.assertEqual(list(expected.values()), list(product(shapes, labels)))
                self.assertNotIn("«".encode(), raw)
                for (start, end), (shape, label) in expected.items():
                    expression = raw[start:end].decode().lower()
                    parameter = "$1" if lang == "sql" else "input"
                    token = parameter if label == "unknown" else label
                    self.assertEqual(expression, token if shape == "direct" else "flag")

    def test_only_complete_unambiguous_boolean_facts_can_add(self):
        yes = dict(complete=True, kind="boolean", value=True)
        no = dict(yes, value=False)
        for fact in ({}, dict(yes, complete=False), dict(yes, value=1), dict(yes, value="true"),
                     dict(yes, kind="integer"), dict(yes, complete=1)):
            self.assertEqual(trial._decide("unknown", dict(state=fact, value={}))["combined"], "unknown")
        self.assertEqual(trial._decide("unknown", dict(state=no, value={}))["combined"], "false")
        self.assertEqual(trial._decide("unknown", dict(state={}, value=yes))["combined"], "true")
        self.assertEqual(trial._decide("unknown", dict(state=no, value=yes))["combined"], "unknown")
        self.assertEqual(trial._decide("true", dict(state=no, value=no))["combined"], "true")

    def test_align_exact_branches_then_join_labels(self):
        raw = ("# 示例\ndef choose(item):\n    flag = True\n    if flag:\n        return 1\n"
               "    return 0\n").encode()
        branch = b"if flag:\n        return 1"
        lo = raw.index(branch)
        row = dict(language="Python", file="STDIN", text=branch.decode(),
                   range={"byteOffset": dict(start=lo, end=lo + len(branch))})

        def predict(*records):
            stream = b"\n".join(json.dumps(r).encode() for r in records)
            return trial._predict("python", raw, stream)

        labels = {(lo + 3, lo + 7): ("local", "true")}
        guesses = predict(row)
        self.assertEqual(trial._grade(guesses, labels)[0]["combined"], "true")
        for invalid in ([row, row], [dict(row, language="Java")], [dict(row, file="wrong")],
                        [dict(row, text="stale")], [dict(row, range={})]):
            with self.assertRaises(ValueError):
                predict(*invalid)
        with self.assertRaises(ValueError):
            trial._grade(predict(), labels)
        with self.assertRaises(ValueError):
            trial._grade(guesses, {(lo + 4, lo + 8): ("local", "true")})

    def test_errors_abstentions_and_losses_have_distinct_counts(self):
        rows = [dict(expected="true", syntax="true", combined="unknown"),
                dict(expected="false", syntax="unknown", combined="true"),
                dict(expected="false", syntax="unknown", combined="false"),
                dict(expected="unknown", syntax="unknown", combined="false"),
                dict(expected="unknown", syntax="unknown", combined="unknown")]
        counts = trial._summary(rows)
        self.assertEqual(counts["total"], dict(sites=5, syntax=1, combined=1, added=1,
                                                wrong=2, unresolved=2, regressions=1))
        self.assertEqual(counts["unknown"]["wrong"], 1)
        self.assertEqual(counts["unknown"]["unresolved"], 1)
        self.assertEqual(counts["false"]["wrong"], 1)

    @unittest.skipUnless(os.getenv("AST_GREP") and os.getenv("CWE_GRAMMARS"),
                         "set AST_GREP and CWE_GRAMMARS for the 11-language comparison")
    def test_all_grammars_and_reproducible_cli(self):
        out = Path(self.enterContext(TemporaryDirectory())) / "trial" / "branches.json"
        with redirect_stdout(StringIO()):
            trial.main(["--out", str(out)])
            first = out.read_bytes()
            trial.main(["--out", str(out)])
        self.assertEqual(first, out.read_bytes())
        report = json.loads(first)
        assert_report(self, report, "branches.json")
        self.assertEqual(set(report["byLanguage"]), set(LANGUAGES))
        for lang, group in report["byLanguage"].items():
            with self.subTest(lang=lang):
                self.assertEqual(len(report["decisions"][lang]), 12)
                self.assertEqual(group["total"]["syntax"], 2)
                self.assertEqual(group["total"]["wrong"], 0)
                self.assertEqual(group["total"]["regressions"], 0)
                self.assertEqual(group["unknown"]["unresolved"], 4)
                for label in ("true", "false"):
                    scores = group[label]
                    self.assertEqual(scores["sites"], 4)
                    self.assertEqual(scores["combined"], scores["added"] + 1)
                    self.assertEqual(scores["combined"] + scores["unresolved"], 4)
        self.assertGreater(report["overall"]["total"]["added"], 0)
