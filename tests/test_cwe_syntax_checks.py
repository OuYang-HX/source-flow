"""Validate classroom pairs, including a negative that must actually be scanned."""
from dataclasses import replace
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from evaluation.cwe import grammars
from evaluation.cwe import syntax_checks as checks


def sample():
    return checks.Pair("edu-py-571-literal", 571, "Python",
                       "# 示例\nif True:\n    pass", "# 示例\nif item:\n    pass",
                       "True", "A literal condition only.")


def document(pair):
    return (f"id: {pair.id}\nlanguage: {pair.language}\nseverity: info\n"
            "message: Classroom literal\nrule:\n  kind: 'true'\n")


def hits(pair):
    examples = checks._examples({pair.id: pair}, pair.language)
    records = []
    for path, (_, positive, source) in examples.items():
        def add(tag, text):
            start = source.index(text.encode())
            span = {"start": start, "end": start + len(text.encode())}
            records.append(dict(file=".\\" + path, text=text, ruleId=tag, language=pair.language,
                                severity="info", range={"byteOffset": span}))

        add("edu-transport", checks._MARKER)
        if positive:
            add(pair.id, pair.focus)
    return examples, records


def stream(records):
    return b"".join((json.dumps(record) + "\n").encode() for record in records)


class SyntaxPairTests(unittest.TestCase):
    def test_each_document_needs_its_own_unique_pair_and_no_fix(self):
        tmp = Path(self.enterContext(TemporaryDirectory()))
        pair = sample()
        rule = tmp / "p.yml"
        rule.write_text(document(pair), encoding="utf-8")
        data = tmp / "p.json"
        with self.assertRaisesRegex(ValueError, "matching JSON"):
            checks.load_pairs(tmp)
        data.write_text(json.dumps([vars(pair)]))
        self.assertEqual(checks.load_pairs(tmp)[0], {pair.id: pair})
        for edit in [document(pair) + "fix: False\n", document(pair).replace("info", "error"),
                     document(pair) + "---\n" + document(pair)]:
            rule.write_text(edit, encoding="utf-8")
            with self.assertRaises(ValueError):
                checks.load_pairs(tmp)
        data.write_text(json.dumps([vars(pair)] * 2))
        with self.assertRaisesRegex(ValueError, "duplicate"):
            checks.load_pairs(tmp)

    def test_example_must_be_independent_of_marker_and_focus_unambiguous(self):
        original = sample()
        for pair in (replace(original, boundary=" "), replace(original, cwe=True),
                     replace(original, negative=original.positive),
                     replace(original, negative=checks._MARKER), replace(original, focus=" "),
                     replace(original, focus="missing"), replace(original, focus="s")):
            with self.subTest(pair=pair), self.assertRaises(ValueError):
                checks._add({}, {}, pair, document(pair))

    def test_utf8_focus_and_both_markers_required(self):
        pair = sample()
        examples, records = hits(pair)
        result = checks._check_hits("Python", examples, stream(records))
        self.assertEqual(result, ({pair.id: "true"}, 0, {}, []))
        for rows, problem in [(records[:-1], "missing file marker"),
                              (records + [records[0]], "unexpected file marker"),
                              (records + [records[1]], "wrong span"),
                              (records + [dict(records[-1], ruleId=pair.id)], "inspected the marker"),
                              ([records[0], records[-1]], "wrong span")]:
            with self.subTest(problem=problem), self.assertRaisesRegex(ValueError, problem):
                checks._check_hits("Python", examples, stream(rows))
        records[1]["range"]["byteOffset"]["start"] -= 2
        with self.assertRaisesRegex(ValueError, "range"):
            checks._check_hits("Python", examples, stream(records))

    def test_negative_cannot_match_even_if_the_positive_is_correct(self):
        pair = sample()
        examples, records = hits(pair)
        raw = pair.negative.encode()
        lo = raw.index(b"item")
        records.append(dict(records[-1], text="item", ruleId=pair.id,
                            range={"byteOffset": {"start": lo, "end": lo + 4}}))
        with self.assertRaisesRegex(ValueError, "negative matched"):
            checks._check_hits("Python", examples, stream(records))

    def test_custom_grammars_are_opt_in_and_pinned_before_extraction(self):
        tmp = Path(self.enterContext(TemporaryDirectory()))
        with patch.dict(os.environ, CWE_GRAMMARS=""):
            self.assertEqual(grammars.arguments("Java", tmp), [])
            with self.assertRaisesRegex(ValueError, "CWE_GRAMMARS"):
                grammars.arguments("arkts", tmp)
        with patch.dict(os.environ, CWE_GRAMMARS=str(tmp)), patch.object(grammars.tarfile, "open") as unpack:
            for lang in grammars.ARCHIVES:
                (tmp / f"{lang}.tgz").write_bytes(b"invalid archive")
                with self.assertRaisesRegex(ValueError, "SHA-256"):
                    grammars.arguments(lang, tmp)
            unpack.assert_not_called()
        self.assertFalse((tmp / "sgconfig.yml").exists())
        with self.assertRaisesRegex(ValueError, "no pinned grammar"):
            grammars._member("sql", "Linux", "other")
        self.assertIn("win32-x64", grammars._member("arkts", "Windows", "AMD64"))

    def test_wrong_version_rejected_before_reading_any_examples(self):
        with patch.object(checks.shutil, "which", return_value="ast-grep"), \
                patch.object(checks.subprocess, "run") as run:
            run.return_value.stdout = "ast-grep 0.0.1"
            with self.assertRaisesRegex(ValueError, "0.51.4"):
                checks.verify("ast-grep", {}, {})
            run.assert_called_once()

    @unittest.skipUnless(os.getenv("AST_GREP"), "set AST_GREP for the syntax transport check")
    def test_real_cli_checks_a_negative_with_changed_condition(self):
        pair = sample()
        rules = {"Python": [document(pair).strip()]}
        result = checks.verify(os.environ["AST_GREP"], {pair.id: pair}, rules)
        self.assertEqual(result["nodeKinds"], {pair.id: "true"})
        control = replace(pair, negative="if True:\n    print(1)")
        with self.assertRaisesRegex(ValueError, "negative matched"):
            checks.verify(os.environ["AST_GREP"], {pair.id: control}, rules)
