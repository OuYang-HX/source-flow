"""Recheck the registered 0.71 comparisons and the uncredited platform disagreements."""
from hashlib import sha256
from unittest import TestCase

from evaluation.quality import (atlas, catalog, paired_catalog, paired_cost, paired_study as study,
                                ports_audit, ports_probe, provenance)
from evaluation.quality.replay import _json
from evaluation.quality.scaling import HERE, digest, read

ROOT = study.ROOT
RECEIPT = "557edcd24f1afc52ed0562c4665a77ccb2a1375b639260962ea768cf670bd62a"


class PairedReleaseTest(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.proof = read(ROOT / "verification.json")
        cls.results = study.observations(ROOT)

    def test_materials(self):
        self.assertEqual(digest(ROOT / "verification.json"), RECEIPT)
        self.assertEqual(self.proof["engineTree"], "75f39a47786281d95c72ebd0f4bc820077d92cfb")
        for key, parent in (("experiments", HERE.parents[1]), ("files", ROOT)):
            for name, checksum in self.proof[key].items():
                self.assertEqual(digest(parent / name), checksum, name)
        checks, controls = study.metadata(ROOT)
        self.assertEqual(self.proof["history"], atlas.metadata(atlas.ROOT)[0]["studies"])
        self.assertEqual(len(checks["history"]), 11)
        self.assertEqual(controls["engine"], self.proof["baseline"])
        self.assertEqual(self.proof["engine"], checks["engine"])

    def test_text_and_protection(self):
        for name, size, guards, held in (("folio", 132, 33, 22), ("sheets", 48, 12, 6)):
            report = self.results[name]
            for section, n, g in [(report["total"], size, guards),
                                  (report["splits"]["heldout"], size // 2, held)]:
                before, after = section["before"], section["after"]
                self.assertEqual((before["unknown"], before["pending"], before["FP"]), (n, n, n // 2))
                self.assertEqual((after["exact"], after["TP"], after["pending"], after["refused"]),
                                 (n, n // 2, n // 2, g))
                self.assertEqual(section["regressions"], 0)
                for key in ("FP", "FN", "missed", "unpaired", "wrong", "unknown", "guardFailures"):
                    self.assertEqual(after[key], 0)

    def test_alignment_does_not_change_queue(self):
        report = self.results["swatches"]
        self.assertEqual(report["queue"], dict(legacy=144, plain=144, aligned=144))
        for group, n, missed in [(report["total"], 120, 36), (report["splits"]["heldout"], 60, 12)]:
            self.assertEqual(group["before"]["FN"], missed)
            after = group["after"]
            self.assertEqual((after["exact"], after["TP"], after["TN"], after["refused"]),
                             (n, n // 2, n // 2, n // 5))
            self.assertEqual((after["FP"], after["FN"], group["regressions"]), (0, 0, 0))

    def test_independent_trace_and_original_scores(self):
        packet = study.load(ROOT, "ports", study.metadata(ROOT)[0])
        seen = []
        for case in ports_probe.boards():
            actual = ports_audit.rows({k: case[k] for k in ("language", "source", "entry", "components", "inputs")})
            key = case["id"]
            anchors = packet["anchors"][key]
            results = packet["answers"][key]
            single, combined = (ports_probe._members(case, replies, arm, anchors)
                                if all(r["complete"] for r in replies) else None
                                for arm, replies in zip(("before", "after"), results[1:], strict=True))
            seen.append(dict(id=key, label=case["rows"], audit=actual, before=single, after=combined))
            self.assertEqual(single, combined)
            self.assertEqual(actual, combined)
        self.assertEqual(read(ROOT / "audit.json"), seen)
        self.assertEqual(sum(item["audit"] is None for item in seen), 16)
        self.assertEqual(sum(item["label"] != item["audit"] for item in seen), 4)
        report = self.results["ports"]
        self.assertEqual(report["total"]["direct"]["FN"], 48)
        for arm in ("before", "after"):
            row = report["total"][arm]
            self.assertEqual((row["exact"], row["wrong"], row["refused"]), (68, 4, 16))
            self.assertEqual((row["TP"], row["FP"], row["FN"]), (48, 0, 0))
            self.assertEqual(report["splits"]["heldout"][arm]["wrong"], 4)
            self.assertEqual(report["models"]["platform"][arm]["wrong"], 4)

    def test_projection_and_origins(self):
        cells = read(ROOT / "projection.json")
        self.assertEqual([(c["cwe"], c["language"]) for c in cells], [(1104, "java"), (1104, "python")])
        for cell in cells:
            key = cell["cwe"], cell["language"]
            item = catalog.lookup(*key, ROOT)
            self.assertEqual(item["sourceFacts"], cell)
            path, rules = paired_catalog.rules(ROOT, *key)
            self.assertEqual(item["rules"], rules)
            self.assertEqual(HERE.parents[1] / item["pack"], ROOT / path)
            self.assertEqual(catalog.lookup(1103, key[1], ROOT), catalog.lookup(1103, key[1], atlas.ROOT))
        rows, facts = catalog.assemble(ROOT)
        self.assertEqual(len(facts), 738)
        self.assertEqual(catalog.export(rows), (ROOT / "overview.csv").read_bytes())
        self.assertEqual(catalog.summarize(rows)["codes"], dict(open=751, fact=120, syntax=79, scored=7))
        history = provenance.entries(ROOT)
        summary = provenance.summary(history, ROOT)
        self.assertEqual((summary["factCells"], summary["distinctNumbers"]), (738, 121))
        self.assertEqual(summary["selection"]["syntax-check"], 622)
        self.assertEqual(len(summary["firstTables"]), 31)
        self.assertEqual(summary["supplementalRecords"], 2)
        self.assertEqual([r for r in history if r["study"] != "evaluation/quality/paired.md"],
                         provenance.entries(atlas.ROOT))

    def test_three_hosts(self):
        verified = self.proof["verifiedHosts"]
        self.assertEqual([verified[h]["os"] for h in paired_cost.HOSTS], ["Linux", "Linux", "Windows"])
        costs = read(ROOT / "timings.json")
        self.assertEqual(set(costs), set(paired_cost.HOSTS))
        for host, values in costs.items():
            item = verified[host]
            self.assertEqual(item["timings"], sha256(_json(values)).hexdigest())
            for key, file in (("answers", "checks"), ("controls", "controls"),
                              ("projection", "projection"), ("audit", "audit")):
                self.assertEqual(item[key], digest(ROOT / (file + ".json")))
            self.assertEqual(item["currentEngineSha256"], self.proof["engine"])
            self.assertEqual(set(values["sameRequests"]), set(paired_cost.SHARED))
            self.assertEqual(set(values["differentOptions"]), set(study.STUDIES))
            self.assertEqual("pr" in values, host == paired_cost.HOSTS[0])
        for row in costs["linux-a"]["pr"]["pr"]["first"].values():
            self.assertEqual(row["samples"], 192)
