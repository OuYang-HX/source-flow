"""Prove that the paired benchmark cannot quietly change its rules or labels."""
from copy import deepcopy
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from evaluation.cwe import engine_delta as delta, replay, transitions
from evaluation.cwe.measure import MODELED, PROFILES
from evaluation.cwe.probe import Capture


def scenario(index, kept):
    return dict(number=index, cwe=369, family="toy", variant="q",
                counts=dict(files=1, arguments=0, annotatedLines=1, scenariosPositive=1,
                            scenariosNegative=1, basicSites=2, guardedSites=2),
                profiles={k: dict(scenarios={"bad": [1, 1, 1], "other": [1, kept, 1]}) for k in PROFILES})


class EngineDeltaTests(unittest.TestCase):
    def test_frozen_protocol_and_ledger(self):
        root = Path(delta.__file__).parent / "results"
        old = json.loads((root / "summary.json").read_bytes())
        new = json.loads((root / "catalog" / "engine-comparison.json").read_bytes())
        self.assertEqual(replay.protocol(), new["trace"]["protocolSha256"])
        self.assertEqual(new["ruleSha256"], old["ruleSha256"])
        self.assertEqual(new["previousLedger"], old["ledgerSha256"])
        self.assertEqual(new["currentLedger"], "a5a4da34c45a889f2992e81c7622b18037994e2ebcfa1cf44c5e583b2209460c")
        self.assertEqual(new["trace"]["files"], old["dataset"]["java_files"])
        self.assertEqual(new["trace"]["captures"], 590494)
        self.assertEqual(new["trace"]["inputSha256"],
                         "f7405c4d74ecba4fece99f06dbe51ea5104fc02bd32a3b1794be2193a4be830e")
        self.assertEqual(new["coverage"]["cases"], 28881)
        audit = new["guardedAudit"]
        self.assertEqual(audit["cases"], 68)
        self.assertEqual(audit["byCwe"]["129"]["added"]["excluded"], 12)
        self.assertEqual(audit["byCwe"]["369"]["removed"]["drop:nonzero"], 112)
        self.assertEqual(audit["byCwe"]["476"]["removed"]["drop:non-null"], 12)
        self.assertEqual(new["profiles"]["guarded"]["fieldEffect"], dict(
            reviewsBefore=42497, reviewsAfter=42385, negativesAdded=12,
            negativesRemoved=124, netRemoved=112, lostPositives=0))
        for profile in PROFILES:
            rows = new["profiles"][profile]["byCwe"]
            self.assertEqual({int(n) for n in rows}, MODELED)
            for n, row in rows.items():
                self.assertEqual(row["negativeTransitions"],
                                 {"removed": {"369": 112, "476": 12}.get(n, 0),
                                  "added": 12 if n == "129" else 0})
                self.assertEqual(row["after"]["tp"], row["before"]["tp"])
        with patch.object(replay.full, "rule_text", return_value="different"):
            with self.assertRaisesRegex(ValueError, "rules"):
                replay.protocol()

    def test_scan_observer_is_transparent_and_includes_file_ranges_and_rules(self):
        def trace(name="F.java", data=b"xy", lo=0, rule="toy"):
            hits = {name: [Capture(lo, lo + 1, rule)]}
            observer = replay.Observer(lambda *args: hits)
            self.assertIs(observer(None, None, None, {name: data}), hits)
            self.assertEqual((observer.files, observer.captures), (1, 1))
            return observer.digest.hexdigest()

        self.assertEqual(trace(), trace())
        self.assertEqual(len({trace(), trace(data=b"xx"), trace(name="G.java"),
                              trace(lo=1), trace(rule="second")}), 5)
        with self.assertRaisesRegex(ValueError, "files"):
            replay.Observer(lambda *args: {})(None, None, None, {"F.java": b"xy"})

    def test_diagnostics_retain_both_directions_and_unknowns(self):
        old = [scenario(1, 1), scenario(2, 0), scenario(3, 1)]
        new = [scenario(1, 0), scenario(2, 1), scenario(3, 1)]
        self.assertEqual(transitions.differences(old, new),
                         {1: (new[0], {"other": "removed"}), 2: (new[1], {"other": "added"})})
        for change in (dict(number=4), dict(profiles={"guarded": {"scenarios": {}}})):
            with self.assertRaises(ValueError):
                transitions.differences(old, [dict(new[0], **change), *new[1:]])
        for reach, expected in ((None, "unknown"), (0, "unknown"), (True, "possible"), (False, "excluded")):
            self.assertEqual(transitions._classify(dict(complete=True, mayReach=reach)), expected)
            self.assertEqual(transitions._classify(dict(complete=False, mayReach=reach)), "unknown")

    def test_same_count_shift_and_stale_receipts_are_rejected(self):
        base = dict(schema=1, primitiveFields=False, protocolSha256=replay.PROTOCOL,
                    engineSha256=replay.engine_digest(),
                    inputSha256="a" * 64, files=2, captures=7, ledgerSha256="old")
        other = dict(base, primitiveFields=True, ledgerSha256="new")
        left = dict(dataset=dict(java_files=2), ledgerSha256="old")
        right = dict(left, ledgerSha256="new")
        self.assertEqual(delta._trace(base, other, left, right)["captures"], 7)
        for update in (dict(files=1), dict(captures=5), dict(inputSha256="b" * 64), dict(engineSha256="old"),
                       dict(primitiveFields=False), dict(ledgerSha256="old"), dict(protocolSha256="other")):
            with self.subTest(change=update), self.assertRaises(ValueError):
                delta._trace(base, dict(other, **update), left, right)

    def test_counts_both_directions_and_rejects_drift(self):
        old = [scenario(1, 0), scenario(2, 1)]
        new = [scenario(1, 1), scenario(2, 0)]
        changes = delta._changes(old, new)
        for profile in PROFILES:
            self.assertEqual(changes[profile][369], {"added": 1, "removed": 1})
        for rows in [new[:1], list(reversed(new)), [dict(new[0], family="other"), new[1]]]:
            with self.assertRaises(ValueError):
                delta._changes(old, rows)
        for issue in ("site", "lost", "label", "overlap"):
            rows = deepcopy(new)
            labels = rows[0]["profiles"]["guarded"]["scenarios"]
            if issue == "site":
                labels["other"][0] += 1
            elif issue == "lost":
                labels["bad"][1] = 0
            elif issue == "label":
                labels["new"] = labels.pop("other")
            else:
                rows[0]["counts"]["guardedOverlap"] = 1
            with self.subTest(issue=issue), self.assertRaises(ValueError):
                delta._changes(old, rows)

    def test_same_inputs_checks_each_baseline(self):
        report = dict(dataset={"java_files": 1}, modeled=sorted(MODELED), ruleSha256="rules",
                      engine=dict(astGrep="a", treeSitter="t", java="j", sourceFlow="v1", python="3.13.2"),
                      profiles={p: dict(byCwe={str(n): dict(baseline=1) for n in MODELED}) for p in PROFILES})
        delta._same_inputs(report, report)
        other = deepcopy(report)
        other["profiles"]["guarded"]["byCwe"]["369"]["baseline"] = 2
        for changed in (other, dict(report, dataset={}), dict(report, ruleSha256="other"),
                        dict(report, engine=dict(report["engine"], java="other")),
                        dict(report, engine=dict(report["engine"], python="3.12.2")),
                        dict(report, engine=dict(report["engine"], sourceFlow="v2"))):
            with self.assertRaises(ValueError):
                delta._same_inputs(report, changed)
