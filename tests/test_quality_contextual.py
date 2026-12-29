"""Offline verification of the public contracts and the first-attempt records."""
from collections import Counter
import csv
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import shutil
from statistics import median
import tempfile
import unittest

from jstring import Inspector
from jstring.inspection import SPECIALIZED, STANDARD
from jstring.review_context import context_pages
from evaluation.quality import (benchmark, catalog, contextual, contextual_evidence as overlay, context_controls,
                                evidence, precision_contract)
from tests.test_quality_advanced import _screen

REFERENCE = evidence.ROOT / "results" / "contexts"


def stored(folder):
    with (folder / "facts.csv").open(encoding="utf-8", newline="") as handle:
        return [{k: v if k in ("language", "contract") else int(v) for k, v in row.items()}
                for row in csv.DictReader(handle)]


class ContextualTests(unittest.TestCase):
    def test_labelled_cells_remain_distinct_from_rules_and_open_cells(self):
        rows, facts = catalog.assemble(REFERENCE)
        published = json.loads((REFERENCE / "census.json").read_bytes())
        raw = catalog.export(rows)
        self.assertEqual(raw, (REFERENCE / "overview.csv").read_bytes())
        self.assertEqual(sha256(raw).hexdigest(), published["csvSha256"])
        self.assertEqual(len(facts), 75)
        self.assertEqual(len(rows), 957)
        self.assertEqual(len(catalog.GRAMMARS), 11)
        for key, value in catalog.summarize(rows).items():
            self.assertEqual(value, published[key])
        self.assertEqual(published["codes"], dict(fact=20, open=852, scored=6, syntax=79))
        self.assertEqual(published["cells"], dict(fact=75, juliet=6, open=9517, outside=263, pair=666))
        self.assertEqual(published["explicitlyNamed"]["open"], 314)
        fact = catalog.lookup(686, "Java", REFERENCE)
        self.assertEqual((fact["status"], fact["exerciseStatus"], fact["rules"]), ("open", "fact", []))
        self.assertEqual(fact["sourceFacts"]["positive"], 41)
        self.assertEqual(catalog.lookup(71, "c", REFERENCE)["exerciseStatus"], "retired")
        self.assertEqual(catalog.lookup(484, "Go", REFERENCE)["exerciseStatus"], "outside")
        self.assertIsNone(catalog.lookup(484, "C++", REFERENCE)["sourceFacts"])

    def test_common_and_specialized_queries_remain_disjoint(self):
        self.assertEqual(len(STANDARD), 16)
        self.assertFalse(set(STANDARD).intersection(SPECIALIZED))
        source = "def layout(x):return x+2\ndef page():return layout(4)"
        view = Inspector({"page.py": source})
        a = source.index("x+2")
        self.assertEqual(len(view.at("page.py", a, a+3)["facts"]), 6)
        result = view.at("page.py", a, a+3, facts="full")["facts"]
        self.assertEqual(tuple(result), STANDARD + SPECIALIZED)
        self.assertEqual(result["contexts"]["contexts"][0]["value"], 6)
        for name in ("contexts", "promotions", "arguments", "uses", "iterations", "representation"):
            self.assertIn(name, SPECIALIZED)
            self.assertEqual(result[name], view.at("page.py", a, a+3, facts=name)["facts"][name])

    def test_recompute_from_reported_positions(self):
        rows, info = overlay.extend(REFERENCE)
        self.assertEqual(Counter(r["cwe"] for r in rows), {195: 2, 686: 4, 687: 5, 834: 2, 1339: 8})
        earlier = stored(REFERENCE.parent / "advanced")
        all_rows = sorted(earlier + rows, key=lambda r: (r["cwe"], r["language"]))
        self.assertEqual(all_rows, stored(REFERENCE))
        coverage = json.loads((REFERENCE / "coverage.json").read_bytes())
        self.assertEqual(evidence.coverage(all_rows), coverage["coverage"])
        self.assertEqual(coverage["coverage"]["open"], 852)
        self.assertEqual(coverage["coverage"]["anyExercise"], 105)
        for k in ("stats", "controls"):
            self.assertEqual(json.loads(json.dumps(info[k])), coverage[k])
        # The same range appears in multiple explicit budget comparisons.
        # The conditional passes remain in the review count.
        self.assertEqual(coverage["stats"]["834"]["python"]["negativeRetained"], 48)

    def test_missing_rows_or_changed_proofs_are_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "trial"
            shutil.copytree(REFERENCE, path)
            for name in ("coordinates", "iterations", "iterations-public", "arguments-public", "promotions-public"):
                f = path / f"{name}.json"
                original = f.read_bytes()
                f.write_bytes(original[:-6])
                with self.subTest(proof=name), self.assertRaises(ValueError):
                    overlay.extend(path)
                f.write_bytes(original)
            with self.assertRaisesRegex(ValueError, "empty"):
                contextual.run(path)

    def test_earliest_raw_disagreements_are_not_edited_out(self):
        initial = contextual._locked("context-initial")
        archive = json.loads((REFERENCE / "control-audit.json").read_bytes())
        audit = context_controls.audit(context_controls.corpus(), initial)
        self.assertEqual(json.loads(json.dumps(audit)), archive["initial"])
        for trial in ("initial", "replay"):
            self.assertEqual(len(archive[trial]["labelMismatches"]), 6)
            self.assertEqual(archive[trial]["groups"]["quarantine"]["reachableWrong"], 6)
            self.assertEqual(archive[trial]["groups"]["width_budget"]["reachableMissing"], 384)
        self.assertEqual(archive["initial"]["groups"]["ordinary"]["excludedCorrect"], 24)
        self.assertEqual(archive["replay"]["groups"]["ordinary"]["excludedCorrect"], 30)
        self.assertFalse(any(archive["replay"]["updateFailures"].values()))

    def test_explicit_fraction_inputs_are_fractional_and_byte_exact(self):
        counts = Counter()
        for (path, source, start, end), expected in precision_contract.cases():
            token = source.encode()[start:end].decode()
            if path.endswith(".rs"):
                token = token[:-3]
            elif path.endswith(".java"):
                token = token.removesuffix("F")
            target = Fraction(expected["numerator"], expected["denominator"])
            self.assertTrue(0 < target < 1)
            self.assertEqual(Fraction(token), target)
            counts[expected["exact"]] += 1
        self.assertEqual(counts, {False: 231, True: 99})

    def test_contract_metadata_does_not_expose_input_values(self):
        fixtures = [
            ("java", b"class Panel {int row(){return 713285;}}", b"713285", "representation", "value"),
            ("py", b"def grid():\n    for n in range(713285): pass\n",
             b"for n in range(713285): pass", "iterations", "count"),
        ]
        for ext, raw, term, fact, field in fixtures:
            for show in (False, True):
                report = _screen(ext, raw, term, fact, show=show)
                item, = report["items"]
                answer = item["after"]["facts"][fact]
                self.assertTrue(answer["complete"], answer)
                self.assertEqual(field in answer, show)
                self.assertEqual("713285" in json.dumps(report), show)
                self.assertNotIn(b"713285", next(context_pages(report)))
                if fact == "iterations":
                    self.assertTrue(item["needsReview"])
                    self.assertIn("after-iterations-conditional-domain", item["reasons"])

    def test_paired_edit_measurements_keep_both_orders(self):
        report = json.loads((REFERENCE / "paired-edits.json").read_bytes())
        self.assertEqual(len(report["hashes"]), 48)
        for measurements in report["facts"].values():
            for version in ("old", "new"):
                run = measurements[version]
                self.assertEqual(run["counts"], dict(coldRepeat=1728, history=1008, pair=864,
                                                      previous=864, updatedRepeat=1728))
                for action in ("cold", "updated"):
                    self.assertEqual(run["semantic"][action], {"exact": 864})
                    for metric in run[action].values():
                        self.assertEqual(len(metric["samples"]), 6)
                        self.assertEqual(round(median(metric["samples"]), 4), metric["median"])

    def test_default_benchmark_always_checks_entire_answers(self):
        for name in ("timing-contextimpl", "timing-contextimpl-repeat"):
            window = json.loads((REFERENCE / f"{name}.json").read_bytes())
            self.assertEqual(benchmark.stats(window["samples"]), window["stats"])
        first = json.loads((REFERENCE / "schema-contextbase.json").read_bytes())
        self.assertNotEqual(*first["inputs"])
        self.assertEqual(first["count"], 200)
        self.assertEqual(first["changes"], [
            [[i, side, "facts", "state", "point"], None, "function-return"]
            for i in range(100) for side in ("after", "before")])

    def test_script_archive_keeps_old_assumptions_and_disagreements(self):
        report = json.loads((REFERENCE / "summary.json").read_bytes())
        data = report["classroom"]
        self.assertEqual(data["script-blind"]["closed"], {"queries": 248, "correct": 246, "miss": 2})
        self.assertEqual(data["script-blind"]["outside"]["correct"], 13)
        self.assertEqual(data["blindToCurrent"], {"outside unknown -> correct": 1})
        self.assertEqual(data["scripts"]["open"], {"queries": 53, "unknown": 53})
        modes = report["eslint"]["facts"]["guards"]
        self.assertEqual(modes["initial"]["raw/if/silent"]["always-false"], 1)
        self.assertEqual(modes["replay"]["raw/if/silent"], {"conditional": 1, "unknown": 116})
        self.assertEqual(modes["replay"]["raw/if/single-warning"]["conditional"], 1)
