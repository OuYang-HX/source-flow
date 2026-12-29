"""Frozen structural protocols, counts, exclusions and changes from the first pass."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from evaluation.quality import catalog, evidence, structural, structural_evidence as se, structural_timing
from jstring.inspection import SPECIALIZED, STANDARD

PUBLISHED = evidence.ROOT / "results" / "structural"


class StructuralEvidence(unittest.TestCase):
    def test_same_inputs_and_grades_without_external_corpora(self):
        with TemporaryDirectory() as tmp:
            out = Path(tmp) / "proof"
            report = structural.run(out)
            self.assertNotIn("typescript", report)
            self.assertEqual(report["sites"], 2230)
            self.assertEqual(len(report["panels"]), 13)
            self.assertTrue(set(report["panels"]) <= set(SPECIALIZED))
            self.assertFalse(set(report["panels"]) & set(STANDARD))
            self.assertEqual(len(STANDARD), 16)
            self.assertEqual(sum((Counter(q["access"]) for q in report["panels"].values()), Counter()),
                             Counter({"public": 2187, "direct-only": 20, "unavailable": 13, "invalid-input": 10}))
            current = report["panels"]["declared_truth"]
            self.assertEqual(current["outcomes"], {"declared":109, "independent":38, "misplaced":2, "protected":92})
            self.assertEqual(current["transitions"]["declared/unresolved/declared/declared"], 109)
            self.assertEqual(current["transitions"]["independent/unresolved/independent/independent"], 12)
            proof = json.loads((out / "declaration-boundaries.json").read_bytes())
            self.assertEqual((len(proof), sum(r["original"] != r["expected"] for r in proof)), (27, 4))
            self.assertTrue(all(r["actual"] == r["expected"] for r in proof))
            self.assertEqual(se.extend(out), se.extend(PUBLISHED))
            with self.assertRaises(ValueError):
                structural.run(out)
            with (out / "boxing-selected.json").open("ab") as stream:
                stream.write(b" ")
            with self.assertRaisesRegex(ValueError, "evidence file changed"):
                se.extend(out)

    def test_published_cells_recompute_without_missing_or_duplicated_controls(self):
        extra, info = se.extend(PUBLISHED)
        self.assertEqual(len(extra), 28)
        self.assertEqual({r["cwe"] for r in extra}, set(se.CONTRACTS))
        self.assertEqual(len(se.CONTRACTS), 17)
        self.assertEqual(info["distinctSelections"], 1008)
        self.assertEqual(info["sharedControls"], 27)
        self.assertEqual(sum(r["positive"]+r["negative"] for r in extra), 1035)
        self.assertEqual(info["excluded"]["1089/repeated"], 21)
        self.assertEqual(info["excluded"]["invocations/outside-loop"], 10)
        self.assertEqual(info["excluded"]["array_ownership/identity-only"], 6)
        self.assertTrue(all(r["positive"] > 0 and r["negative"] > 0 for r in extra))
        self.assertEqual(sum(r["positiveMissed"] + r["negativeRetained"] + r["unknown"] for r in extra), 0)
        _, old = catalog.assemble(evidence.ROOT / "results" / "lexical")
        rows, facts = catalog.assemble(PUBLISHED)
        self.assertEqual(sorted([*old.values(), *extra], key=lambda x: (x["cwe"], x["language"])),
                         list(facts.values()))
        self.assertEqual(catalog.export(rows), (PUBLISHED / "overview.csv").read_bytes())
        stats = catalog.summarize(rows)
        self.assertEqual(stats["cells"], dict(pair=666, juliet=6, fact=117, outside=263, open=9475))
        self.assertEqual(stats["explicitlyNamed"], dict(pair=67, juliet=3, fact=12, open=309))
        self.assertEqual(stats["codes"], dict(open=832, syntax=79, fact=40, scored=6))
        self.assertEqual(catalog.lookup(1089, "sql", PUBLISHED)["sourceFacts"]["positive"], 4)

    def test_first_eligible_polarity_cannot_be_overwritten_by_later_answers(self):
        facts = se._Facts()
        one = ("a.sql", "sample", 0, 2)
        facts.record(1089, one, True, None)
        facts.record(1089, one, False, False)
        self.assertEqual(facts.excluded["1089/repeated"], 1)
        self.assertEqual(facts.counts[1089, "sql"]["negative"], 0)
        self.assertEqual(facts.counts[1089, "sql"]["unknown"], 1)

    def test_upstream_is_not_pooled_with_local_trials(self):
        report = json.loads((PUBLISHED / "summary.json").read_bytes())
        self.assertEqual(len(report["evidence"]), 32)
        for name, digest in report["evidence"].items():
            if (PUBLISHED / name).exists():
                self.assertEqual(sha256((PUBLISHED / name).read_bytes()).hexdigest(), digest)
        paired = report["typescript"]["combined"]
        self.assertEqual((paired["range/additional/agree"], paired["range/unresolved"]), (1, 11))
        self.assertEqual((paired["start/ordinary/agree"], paired["start/additional/agree"],
                          paired["start/unresolved"]), (18, 8, 34))
        self.assertEqual(paired["silent/additional/-"], 1)
        self.assertFalse(any("conflict" in key or "opposite" in key for key in paired))

    def test_specialized_timings_check_every_repeated_answer(self):
        with self.assertRaises(ValueError):
            structural_timing.run(0)
        published = json.loads((PUBLISHED / "special-aliasengine.json").read_bytes())
        summary = json.loads((PUBLISHED / "summary.json").read_bytes())
        self.assertEqual(published["engineSha256"], summary["engineSha256"])
        self.assertEqual(published["protocol"], structural.PROTOCOL)
        for key, result in structural_timing.run(1)["samples"].items():
            self.assertEqual(result["sites"], published["samples"][key]["sites"])
            self.assertEqual(len(result["samplesNs"][0]), 3)
            self.assertEqual(len(result["answers"]), 64)

    def test_paired_trials_have_matching_results_in_all_four_runs(self):
        from evaluation.quality import benchmark
        reports = list(PUBLISHED.glob("timing-aliasengine*.json"))
        self.assertEqual(len(reports), 4)
        for path in reports:
            observed = json.loads(path.read_bytes())
            self.assertEqual(benchmark.stats(observed["samples"]), observed["stats"])
