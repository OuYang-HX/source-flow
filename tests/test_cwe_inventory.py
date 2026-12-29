"""Offline accounting plus an optional replay with the pinned XML and CLI."""
from collections import Counter
import csv
from dataclasses import replace
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from evaluation.cwe import branch_trial, example, inventory, matrix, probe, store_trial
from evaluation.cwe import syntax_checks, syntax_trial, taxonomy
from jstring.languages import LANGUAGES

CATALOG = inventory.ROOT / "results" / "catalog"


def saved(name):
    return json.loads((CATALOG / name).read_bytes())


def read_table(name):
    with (CATALOG / name).open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source))


def assert_same(test, actual, reference):
    test.assertEqual(actual.read_text(encoding="utf-8"), reference.read_text(encoding="utf-8"), reference.name)


class AssessmentTests(unittest.TestCase):
    def test_group_check_rejects_duplicates_omissions_and_spurious_numbers(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        (folder / "1.json").write_text('{"syntax": [1, 2]}')
        self.assertEqual(inventory.scope(folder), {1: "syntax", 2: "syntax"})
        for text in ['{"value": [2]}', '{"value": [4, 3]}', '{"value": [true]}', '{"typo": [3]}',
                     '{"value": [4], "value": [5]}', '{"retired": [5]}']:
            (folder / "2.json").write_text(text)
            with self.subTest(text=text), self.assertRaises(ValueError):
                inventory.scope(folder)

    def test_no_inherited_or_cross_language_coverage(self):
        leaf = taxonomy.Entry(1, "Stable", "Base", "Simple", True, False, True, (2,), "Leaf",
                              language_names=("C++", "JavaScript", "SQL", "Ruby"),
                              language_classes=("Not Language-Specific",))
        entries = {1: leaf, 2: replace(leaf, cwe=2, abstraction="Pillar", parents=()),
                   3: replace(leaf, cwe=3, status="Deprecated", parents=())}
        groups = {1: "syntax", 2: "decompose"}
        sample = syntax_checks.Pair("x", 1, "JavaScript", "", "", "", "")
        pairs = {sample.id: sample}
        rows = list(inventory.classify(entries, groups, pairs, {1: 5, 3: 9}, {}))
        self.assertEqual([r["coverage"] for r in rows], ["syntax", "open", "retired"])
        self.assertEqual(rows[0]["projectLanguagesNamed"], "javascript|cpp|sql")
        self.assertEqual(rows[0]["languageIndependent"], 1)
        self.assertEqual(rows[2]["julietCases"], 9)
        measured, parent, historical = matrix.cells(rows, pairs)
        self.assertEqual(measured["javascript"], "pair")
        for lang in set(LANGUAGES) - {"javascript"}:
            self.assertEqual(measured[lang], "open")
        for lang in LANGUAGES:
            self.assertEqual(parent[lang], "open")
            self.assertEqual(historical[lang], "retired")
        for wrong in [{1: "syntax"}, {**groups, 3: "syntax"}, {**groups, 2: "types"}]:
            with self.assertRaises(ValueError):
                list(inventory.classify(entries, wrong, pairs, {}, {}))
        with self.assertRaisesRegex(ValueError, "deprecated"):
            list(inventory.classify(entries, groups, {"x": replace(sample, cwe=3)}, {}, {}))

    def test_published_ledger_accounts_for_all_languages_and_exclusions(self):
        report, table = saved("inventory.json"), read_table("matrix.csv")
        self.assertEqual(report["catalogSha256"], taxonomy.CATALOG_SHA256)
        self.assertEqual((len(table), len({r["cwe"] for r in table})), (985, 985))
        self.assertEqual(Counter(r["coverage"] for r in table), report["byCoverage"])
        active = {int(r["cwe"]) for r in table if r["coverage"] != "retired"}
        self.assertEqual(active, inventory.scope().keys())
        self.assertEqual(len(active), 957)
        self.assertEqual(sum(int(r["languageIndependent"]) for r in table if int(r["cwe"]) in active), 770)
        self.assertEqual(tuple(matrix.GRAMMARS), LANGUAGES)
        measured = {int(r["cwe"]) for r in table if r["coverage"] in ("syntax", "scored")}
        self.assertEqual(measured, matrix.EXERCISES.keys())
        details = read_table("rules.csv")
        exclusions = read_table("outside.csv")
        observed = {(int(r["cwe"]), r["language"]) for r in details}
        outside = {(int(r["cwe"]), r["language"]) for r in exclusions if r["reason"].strip()}
        self.assertEqual(len(outside), len(exclusions))
        self.assertTrue(outside.isdisjoint(observed))
        _, graded = inventory.juliet()
        scores = {(n, "java") for n in graded}
        cells = {status: {(int(r["cwe"]), lang) for r in table for lang in LANGUAGES if r[lang] == status}
                 for status in ("pair", "juliet", "outside", "open", "retired")}
        self.assertEqual(cells["pair"] | cells["juliet"], observed | scores)
        self.assertEqual(cells["juliet"], scores)
        self.assertEqual(len(observed | scores), report["matrix"]["measuredCells"])
        self.assertEqual(cells["outside"], outside)
        self.assertEqual(sum(map(len, cells.values())), 985 * len(LANGUAGES))
        self.assertEqual(cells["open"], {(n, lang) for n in active - measured for lang in LANGUAGES})
        self.assertEqual(report["matrix"]["unmeasuredNamedWithinMeasured"], [])
        self.assertEqual(report["matrix"]["explicitlyNamedWithinActive"], 391)
        self.assertIn((484, "go"), outside)
        self.assertIn((484, "cpp"), observed)

    def test_exact_public_yaml_and_syntax_pairs(self):
        pairs, rules = syntax_checks.load_pairs()
        result = saved("inventory.json")["verification"]
        ids = {p.cwe for p in pairs.values()}
        self.assertEqual((len(pairs), len(ids)), (666, 85))
        self.assertEqual(len(ids - set(saved("inventory.json")["scoredCWEs"])), 79)
        self.assertEqual(result["sha256"], "28bde49b67af4370e80eccdd99733dc865b5fad8151d2a962bcdb3161fbd40e6")
        self.assertEqual(result["sha256"], syntax_checks.fingerprint(pairs, rules))
        self.assertEqual(result["nodeKinds"].keys(), pairs.keys())
        self.assertEqual(result["pairs"], len(pairs))
        self.assertEqual(result["sameCweNegativeHits"], [])
        crlf = syntax_checks.crlf_pairs(pairs)
        self.assertEqual(result["crlfUtf8"]["sha256"], syntax_checks.fingerprint(crlf, rules))
        for tag, p in crlf.items():
            self.assertIn("示例", p.positive)
            self.assertNotIn("\n", p.negative.replace("\r\n", ""))
            self.assertEqual(p.positive.count(p.focus), 1, tag)
        self.assertEqual(Counter(x["rule"] for x in read_table("rules.csv")), Counter(pairs.keys()))
        for lang, label in matrix.GRAMMARS.items():
            raw = (CATALOG / "rules" / f"{lang}.yml").read_text("utf-8")
            self.assertEqual(raw, "\n---\n".join(rules[label]) + "\n")
            self.assertNotIn(syntax_checks._MARKER, raw)
        self.assertEqual((CATALOG / "juliet-java.yml").read_text("utf-8"), probe.rule_text())

    def test_single_cell_lookup_includes_real_examples_or_the_precise_limit(self):
        result = example.lookup(484, "C++")
        self.assertEqual(result["language"], "cpp")
        self.assertEqual(result["status"], "pair")
        for row in result["rules"]:
            self.assertIn("language: Cpp", row["yaml"])
            self.assertNotEqual(row["positive"], row["negative"])
            self.assertIn(row["focus"], row["positive"])
        self.assertIn("贯穿", example.lookup(484, "go")["reason"])
        self.assertEqual(example.lookup(78, "java")["status"], "open")
        self.assertEqual(example.lookup(533, "ts")["status"], "retired")
        self.assertIn("unsupported SQL statement", example.lookup(1052, "sqlite")["rules"][0]["incompleteFacts"])
        for number, tags in inventory.juliet()[1].items():
            result = example.lookup(number, "java")
            self.assertEqual(result["status"], "juliet")
            self.assertCountEqual([r["id"] for r in result["rules"]], tags)
        for args in [(398, "java"), (484, "other")]:
            with self.assertRaises(ValueError):
                example.lookup(*args)

    def test_comparisons_keep_stable_inputs_and_separate_denominators(self):
        before, current = saved("branches-before.json"), saved("branches.json")
        self.assertEqual(before["sourceSha256"], current["sourceSha256"])
        for lang in LANGUAGES:
            raw, labels = branch_trial._corpus(lang)
            self.assertEqual(sha256(raw).hexdigest(), current["sourceSha256"][lang])
            self.assertEqual(len(current["decisions"][lang]), len(labels))
        for key, initial in (("initial", True), ("trial", False)):
            report = saved(f"syntax-{key}.json")
            tags, raw = syntax_trial._profile(initial)
            self.assertEqual(sha256(raw).hexdigest(), report["ruleSha256"])
            self.assertEqual(sorted(set(tags.values())), report["javaCWEs"])
        first, later = saved("syntax-initial.json"), saved("syntax-trial.json")
        self.assertEqual(first["ruleSha256"], "d35c4e73d86d61b2eca8c2129d531af63cb601b2681855bf6eff61e0545afab5")
        self.assertEqual(later["ruleSha256"], "3a57647771bb4fbfb1defb731a063e3c91ff7c01a11c92eee33e7374922344bf")
        self.assertEqual([(r["overall"]["badHit"], r["overall"]["bad"]) for r in (first, later)],
                         [(38, 577), (38, 647)])
        self.assertLessEqual(set(first["javaCWEs"]), set(later["javaCWEs"]))
        for n, row in first["byCwe"].items():
            for key in ("cases", "files", "bad", "good", "pairedCases", "badHit", "goodHit"):
                self.assertEqual(row[key], later["byCwe"][n][key])
        self.assertEqual(sha256(store_trial.RULES).hexdigest(), saved("store-trial.json")["ruleSha256"])

    def test_do_not_publish_changed_rule_or_ledger(self):
        folder = Path(self.enterContext(TemporaryDirectory())) / "unverified"
        result = saved("inventory.json")
        with self.assertRaisesRegex(ValueError, "unverified rule"):
            inventory.write([], result, folder, ({}, {}))
        with self.assertRaisesRegex(ValueError, "rows changed"):
            inventory.write([], result, folder)
        self.assertFalse(folder.exists())

    @unittest.skipUnless(all(os.getenv(name) for name in ("AST_GREP", "CWE_GRAMMARS", "CWE_CATALOG_ZIP")),
                         "set AST_GREP, CWE_GRAMMARS and CWE_CATALOG_ZIP for full catalog replay")
    def test_replay_catalog_including_all_positive_and_negative_inputs(self):
        out = Path(self.enterContext(TemporaryDirectory()))
        rows, result = inventory.build(Path(os.environ["CWE_CATALOG_ZIP"]), os.environ["AST_GREP"])
        inventory.write(rows, result, out)
        expected = {Path(name) for name in ("inventory.csv", "inventory.json", "matrix.csv",
                                            "outside.csv", "rules.csv", "juliet-java.yml")}
        expected.update(Path("rules", f"{lang}.yml") for lang in LANGUAGES)
        self.assertEqual(expected, {p.relative_to(out) for p in out.rglob("*") if p.is_file()})
        for path in sorted(expected):
            assert_same(self, out / path, CATALOG / path)
