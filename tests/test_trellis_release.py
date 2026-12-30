"""Recompute the 0.72 evidence from public, frozen drawing exercises."""
from hashlib import sha256
from unittest import TestCase

from evaluation.cwe import taxonomy
from evaluation.quality import paired_study as prior, trellis_cost as cost, trellis_study as study
from evaluation.quality.replay import _json
from evaluation.quality.scaling import HERE, digest, read

ROOT = study.ROOT
RECEIPT = "29197bbb270eaf6cbeedb6b2e5e55cbc5bdbc40785bf0f821468da269533fc90"


class TrellisRelease(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.proof = read(ROOT / "verification.json")
        cls.results = study.observations()

    def test_materials_and_prior_answers(self):
        self.assertEqual(digest(ROOT / "verification.json"), RECEIPT)
        self.assertEqual(self.proof["engineTree"], "82f96fb8fd19624f7347feb51e46f33b992d1167")
        for key, parent in (("experiments", HERE.parents[1]), ("files", ROOT)):
            for name, checksum in self.proof[key].items():
                self.assertEqual(digest(parent / name), checksum, name)
        answers, controls = study.metadata()
        self.assertEqual(self.proof["history"], prior.metadata()[0]["studies"])
        self.assertEqual(len(answers["history"]), 4)
        self.assertEqual(controls["engine"], self.proof["baseline"])
        self.assertEqual(answers["engine"], self.proof["engine"])
        self.assertEqual(study.register(), read(study.probe.ROOT / "registration.json"))
        totals = {k: {i: w for i, w in r.items() if i != "records"} for k, r in self.results.items()}
        self.assertEqual(_json(totals), (ROOT / "scores.json").read_bytes())

    def test_complete_argument_and_callers(self):
        for name, size, guards, dropped, positions in (("sprig", 240, 60, 120, 7020),
                                                       ("vine", 180, 40, 60, 4232)):
            rs = self.results[name]
            self.assertEqual((rs["positions"], rs["targets"]), (positions, size + guards))
            self.assertEqual(rs["audit"], dict(resolved=size, different=0, additional=0))
            self.assertEqual(len(rs["languages"]), 10)
            self.assertEqual(rs["total"]["before"]["unknown" if name == "sprig" else "wrong"], size)
            for group in rs["splits"].values():
                before, after = group["before"], group["after"]
                self.assertEqual((before["pending"], before["FP"], before["FN"]), (size//2, dropped//2, 0))
                self.assertEqual((after["exact"], after["TN"], after["refused"]), (size//2, dropped//2, guards//2))
                self.assertEqual(after["pending"], (size-dropped)//2)
                self.assertEqual(group["regressions"], 0)
                for field in ("FP", "FN", "missed", "wrong", "unknown", "guardFailures"):
                    self.assertEqual(after[field], 0)

    def test_paired_and_unpaired_are_both_retained(self):
        rs = self.results["frieze"]
        self.assertEqual((rs["positions"], rs["targets"]), (2024, 176))
        self.assertEqual(rs["languages"]["sql"]["after"]["unpaired"], 16)
        for group in rs["splits"].values():
            after = group["after"]
            self.assertEqual(after, group["before"])
            self.assertEqual((after["exact"], after["unpaired"], after["wrong"]), (80, 8, 0))
            self.assertEqual((after["TP"], after["FP"], after["FN"], after["TN"]), (44, 4, 0, 40))
            self.assertEqual(group["hints"], dict(unmapped=40, result=40, absent=8))
            self.assertEqual((group["pending"], group["changedWithoutResult"], group["equalWithResult"]),
                             (96, 4, 0))

    def test_frozen_catalog_scope(self):
        gaps = read(ROOT / "gaps.json")
        self.assertEqual(self.proof["catalogArchive"], taxonomy.CATALOG_SHA256)
        self.assertEqual(gaps["selected"], 957 * 11)
        self.assertEqual(gaps["fullCatalog"]["codes"], dict(open=751, fact=120, syntax=79, scored=7))
        self.assertEqual(gaps["cells"], dict(open=8853, pair=666, fact=738, juliet=7, outside=263))

    def test_three_hosts(self):
        verified = self.proof["verifiedHosts"]
        self.assertEqual([verified[h]["os"] for h in cost.HOSTS], ["Linux", "Linux", "Windows"])
        self.assertEqual(len({r["sortedSourceSha256"] for r in verified.values()}), 1)
        saved = read(ROOT / "timings.json")
        self.assertEqual(set(saved), set(cost.HOSTS))
        self.assertEqual(_json(cost.timings()), (ROOT / "timings.json").read_bytes())
        for host, values in saved.items():
            item = verified[host]
            self.assertEqual(item["timings"], sha256(_json(values)).hexdigest())
            self.assertEqual(item["answers"], digest(ROOT / "checks.json"))
            self.assertEqual(item["controls"], digest(ROOT / "controls.json"))
            self.assertEqual(item["currentEngineSha256"], self.proof["engine"])
            self.assertEqual(set(values["sameRequests"]), set(cost.SHARED))
            self.assertEqual(set(values["differentOptions"]), set(study.probe.SCENARIOS))
            self.assertEqual("pr" in values, host == cost.HOSTS[0])
        for row in saved["linux-a"]["pr"]["pr"]["first"].values():
            self.assertEqual(row["samples"], 192)
