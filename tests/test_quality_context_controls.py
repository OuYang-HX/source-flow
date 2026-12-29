"""Offline checks on the follow-up controls, without querying any engine."""
import json
import unittest
from collections import Counter
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256

from evaluation.quality.context_controls import (
    CROSS_FILE, INVENTORY_HASH, LANGUAGES, VERSIONS, audit, corpus, inventory, label_check,
)
from evaluation.quality.context_oracle import _reference, chain_score


def mock_archive(cases):
    """Artificial evidence for testing the split. Never load the measured results."""
    rows, totals = [], Counter()
    for case in cases:
        expected = _reference(case)
        proofs = expected.copy()
        if case.name == "shared_argument":
            proofs[case.expected[1][0]] = ("int", 94)
        totals.update(chain_score(case, proofs, set()))
        rows.append(dict(name=case.name, extension=case.extension, boundary=case.boundary,
                         seed=case.seed, expected=list(expected.items()), uncertain=case.uncertain,
                         unrelated=case.unrelated, proofs=list(proofs.items()), partial=[],
                         complete=not case.boundary, error=None))
    primary = dict(fact="contexts", sha256=json.loads(inventory(cases))["sha256"],
                   total=dict(chains=totals), queries=rows)
    updates = [dict(lang=ext, variant=version, stable=True, precise=True, independent=True,
                    oneChange=True) for ext in CROSS_FILE for version in VERSIONS]
    return json.loads(json.dumps(dict(primary=primary, updates=updates)))


class ContextControlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = corpus()
        cls.archive = mock_archive(cls.cases)

    def test_frozen_geometry_and_denominators(self):
        self.assertEqual(len(self.cases), 83)
        self.assertEqual(sha256(inventory(self.cases).encode()).hexdigest(), INVENTORY_HASH)
        self.assertEqual(sum(bool(c.boundary) for c in self.cases), 10)
        self.assertEqual(sum(len(c.uncertain) for c in self.cases), 5)
        self.assertEqual(Counter(type(v).__name__ for c in self.cases for _, v in c.expected),
                         {"int": 697, "NoneType": 30})

    def test_arithmetic_identifies_original_error_and_detects_a_new_one(self):
        before = deepcopy(self.cases)
        issues = label_check(self.cases)
        self.assertEqual([(i["extension"], i["name"], i["label"], i["computed"]) for i in issues],
                         [(ext, "shared_argument", 43, 94) for ext in LANGUAGES])
        self.assertEqual(before, self.cases)
        case = self.cases[0]
        edited = replace(case, expected=(*case.expected[:-1], (case.expected[-1][0], 999)))
        self.assertEqual(label_check([edited])[0]["computed"], 37)
        with self.assertRaises(ValueError):
            inventory([edited, *self.cases[1:]])

    def test_quarantine_does_not_rewrite_raw_totals(self):
        before = deepcopy(self.archive)
        result = audit(self.cases, self.archive)
        self.assertEqual(before, self.archive)
        self.assertEqual(result["raw"]["chains"]["reachableWrong"], 6)
        self.assertEqual(result["groups"]["quarantine"]["reachableWrong"], 6)
        self.assertEqual(result["groups"]["quarantine"]["reachableCorrect"], 6)
        self.assertEqual(result["groups"]["ordinary"]["snapshots"], 65)
        self.assertEqual(result["groups"]["ordinary"]["reachable"], 97)
        self.assertEqual(result["groups"]["depth_budget"]["reachable"], 12)
        self.assertEqual(result["groups"]["width_budget"]["reachable"], 576)

    def test_reordered_rows_lost_evidence_and_missing_updates_are_rejected(self):
        for mutation in ("reorder", "drop", "update"):
            data = deepcopy(self.archive)
            rows = data["primary"]["queries"]
            if mutation == "reorder":
                rows[0], rows[1] = rows[1], rows[0]
            elif mutation == "drop":
                rows[0]["proofs"].pop()
            else:
                data["updates"].pop()
            with self.assertRaises(ValueError):
                audit(self.cases, data)

    def test_snapshot_identity_and_same_width_changes(self):
        for ext in CROSS_FILE:
            versions = {c.name: c for c in self.cases if c.extension == ext and c.name in VERSIONS}
            base = versions["peers"]
            (left,), (right,) = dict(base.expected)
            self.assertNotEqual(left.file, right.file)
            self.assertEqual(left[1:], right[1:])
            for key in ("caller_change", "target_change"):
                modified = versions[key]
                self.assertEqual(base.seed, modified.seed)
                self.assertEqual(dict(base.expected).keys(), dict(modified.expected).keys())
                self.assertNotEqual(dict(base.expected), dict(modified.expected))
            self.assertEqual(versions["restore"].sources, base.sources)
        data = deepcopy(self.archive)
        data["updates"][3]["stable"] = False
        result = audit(self.cases, data)
        self.assertEqual(result["updates"], 35)
        self.assertEqual(result["updateFailures"], dict(stable=1, precise=0, independent=0, oneChange=0))


if __name__ == "__main__":
    unittest.main()
