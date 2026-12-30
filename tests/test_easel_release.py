"""Check frozen grades, separately labelled diagnostics and the 0.73 ledger."""
from hashlib import sha256
from unittest import TestCase

from evaluation.quality import (catalog, easel_catalog, easel_cost as cost, easel_followup,
                                easel_study as study, paired_study, provenance)
from evaluation.quality.replay import _json
from evaluation.quality.scaling import HERE, digest, read

ROOT = study.ROOT
RECEIPT = "79083ed9da6fec65a966311ea2b2f0e3a9b6396ba2b713d7a2e47ddb3a61616a"


class EaselRelease(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.proof = read(ROOT / "verification.json")
        cls.results = study.observations()

    def test_registered_materials_and_hashes(self):
        self.assertEqual(digest(ROOT / "verification.json"), RECEIPT)
        self.assertEqual(self.proof["engineTree"], "7c73b5b9edb912abe4ae42da6e46597461844ccc")
        self.assertEqual(self.proof["auditTree"], "a1078204a3950512c3021dcc5902c484d699809a")
        for section, parent in (("experiments", HERE.parents[1]), ("files", ROOT)):
            for name, checksum in self.proof[section].items():
                self.assertEqual(digest(parent / name), checksum, name)
        checks, controls = study.metadata()
        self.assertEqual(self.proof["history"], checks["history"])
        self.assertEqual(len(checks["history"]), 8)
        self.assertEqual(controls["engine"], self.proof["baseline"])
        self.assertEqual(checks["engine"], self.proof["engine"])
        self.assertEqual(study.register(), read(study.probe.ROOT / "registration.json"))
        totals = {k: {i: w for i, w in r.items() if i != "records"} for k, r in self.results.items()}
        self.assertEqual(_json(totals), (ROOT / "scores.json").read_bytes())

    def test_strict_and_declared_resolution(self):
        report = self.results["border"]
        self.assertEqual((report["positions"], report["targets"]), (8684, 240))
        self.assertEqual(report["languages"]["cpp"]["after"]["unknown"], 18)
        self.assertEqual(report["total"]["independent"], 0)
        for group, n in ((report["total"], 6), (report["splits"]["heldout"], 3)):
            before, after = group["before"], group["after"]
            self.assertEqual((before["unknown"], before["pending"], before["FP"]), (30*n, 30*n, 10*n))
            self.assertEqual((after["exact"], after["unknown"], after["refused"]), (27*n, 3*n, 10*n))
            self.assertEqual((after["TP"], after["FP"], after["pending"]), (20*n, n, 21*n))
            for key in ("missed", "wrong", "FN", "guardFailures"):
                self.assertEqual(after[key], 0)
            self.assertEqual(group["regressions"], 0)

    def test_old_pairs_are_still_pending_and_new_misses_are_preserved(self):
        earlier, group = (self.results[name]["total"] for name in ("revisit", "surround"))
        self.assertEqual((earlier["regular"], earlier["before"]["unpaired"], earlier["newlyPaired"]),
                         (176, 16, 16))
        self.assertEqual(earlier["queue"], dict(before=192, after=176))
        self.assertEqual((earlier["after"]["exact"], earlier["after"]["FN"]), (176, 0))
        self.assertEqual((group["regular"], group["protection"], group["newlyPaired"]), (176, 88, 0))
        self.assertEqual(group["queue"], dict(before=320, after=320))
        for arm in ("before", "after"):
            row = group[arm]
            self.assertEqual((row["exact"], row["missed"], row["FN"], row["guardFailures"]), (160, 16, 8, 8))
        self.assertEqual(self.results["surround"]["languages"]["sql"]["after"]["missed"], 16)

    def test_independent_component_routes(self):
        group = self.results["canvas"]["total"]
        self.assertEqual((group["regular"], group["witnesses"], group["steps"]), (96, 176, 440))
        self.assertEqual((group["independent"], group["noLabelAgreement"], group["noAnswerAgreement"]), (96, 0, 0))
        for arm in ("before", "after"):
            row = group[arm]
            self.assertEqual((row["exact"], row["refused"], row["TP"], row["TN"]), (96, 16, 48, 48))

    def test_diagnostics_are_separate(self):
        folder = ROOT / "followup"
        change = easel_followup.recount(ROOT, folder)
        self.assertEqual(_json(change), (folder / "scores.json").read_bytes())
        self.assertEqual(change["operands"], dict(checked=180, disagreement=0, unknown=18,
                                                   different=0, notChecked=0, guardAbstentions=60, guardAnswers=0))
        follow = change["surround"]
        self.assertEqual((follow["targets"], follow["positions"]), (264, 1056))
        group = follow["total"]
        self.assertEqual(group["queue"], dict(before=368, after=352))
        self.assertEqual(group["newlyPaired"], 16)
        self.assertEqual(group["before"]["unpaired"], 16)
        self.assertEqual(group["after"]["unknown"], 16)
        for arm in ("before", "after"):
            row = group[arm]
            self.assertEqual((row["exact"], row["missed"], row["FN"], row["refused"]), (160, 0, 0, 88))
            self.assertEqual((row["TP"], row["FP"]), (88, 8))

    def test_four_new_cells_and_old_rows(self):
        cells = read(ROOT / "projection.json")
        self.assertEqual([(c["cwe"], c["language"]) for c in cells],
                         [(code, lang) for code in (1101, 1103) for lang in ("java", "python")])
        for cell in cells:
            key = cell["cwe"], cell["language"]
            item = catalog.lookup(*key, ROOT)
            self.assertEqual(item["sourceFacts"], cell)
            self.assertFalse(catalog.lookup(*key, paired_study.ROOT)["sourceFacts"])
            path, rules = easel_catalog.rules(ROOT, *key)
            self.assertEqual(item["rules"], rules)
            self.assertEqual(HERE.parents[1] / item["pack"], ROOT / path)
        rows, facts = catalog.assemble(ROOT)
        self.assertEqual(len(facts), 742)
        self.assertEqual(catalog.export(rows), (ROOT / "overview.csv").read_bytes())
        census = catalog.summarize(rows)
        self.assertEqual(census["codes"], dict(open=749, fact=122, syntax=79, scored=7))
        self.assertEqual(census["cells"], dict(open=8849, fact=742, outside=263, pair=666, juliet=7))
        history = provenance.entries(ROOT)
        summary = provenance.summary(history, ROOT)
        self.assertEqual((summary["factCells"], summary["distinctNumbers"]), (742, 123))
        self.assertEqual(summary["selection"]["syntax-check"], 626)
        self.assertEqual(len(summary["firstTables"]), 32)
        self.assertEqual(summary["supplementalRecords"], 2)
        self.assertEqual([r for r in history if r["study"] != "evaluation/quality/easel.md"],
                         provenance.entries(paired_study.ROOT))

    def test_measurements_and_platforms(self):
        measured = cost.timings()
        self.assertEqual(_json(measured), (ROOT / "timings.json").read_bytes())
        verified = self.proof["verifiedHosts"]
        self.assertEqual([verified[h]["os"] for h in cost.HOSTS], ["Linux", "Linux", "Windows"])
        for host, values in measured.items():
            item = verified[host]
            self.assertEqual(item["timings"], sha256(_json(values)).hexdigest())
            for key, file in (("answers", "checks"), ("controls", "controls"), ("revisit", "revisit"),
                              ("projection", "projection"), ("diagnostic", "followup/checks")):
                self.assertEqual(item[key], digest(ROOT / (file + ".json")))
            self.assertEqual(item["currentEngineSha256"], self.proof["engine"])
            self.assertEqual(set(values["sameRequests"]), set(cost.SHARED))
            self.assertEqual(set(values["differentOptions"]), set(study.probe.SCENARIOS))
            self.assertEqual("pr" in values, host == cost.HOSTS[0])
        for row in measured[cost.HOSTS[0]]["pr"]["pr"]["first"].values():
            self.assertEqual(row["samples"], 192)
