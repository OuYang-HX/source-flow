"""Regrade the first and corrected batches, including the initial SQL regression."""
from hashlib import sha256
from unittest import TestCase

from evaluation.quality import fresco_cost as cost, fresco_study as study
from evaluation.quality.replay import _json
from evaluation.quality.scaling import HERE, digest, read

ROOT = study.ROOT
FIRST = ROOT / "first"
RECEIPT = "a36a642839a83f192d98d3c191a8055a4ac37c27d252cc07f8bc53acda746985"


class FrescoRelease(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.proof = read(ROOT / "verification.json")
        cls.initial = study.observations(FIRST)
        cls.fixed = study.observations()

    def test_versions_sources_and_scores(self):
        self.assertEqual(digest(ROOT / "verification.json"), RECEIPT)
        self.assertEqual(self.proof["firstTree"], "d55795c568e123b416d83de6973da35165ef2fc6")
        self.assertEqual(self.proof["engineTree"], "c3611b69dd55ad4c6075803266298b5213c189d9")
        for section, parent in (("experiments", HERE.parents[1]), ("files", ROOT)):
            for name, checksum in self.proof[section].items():
                self.assertEqual(digest(parent / name), checksum, name)
        self.assertEqual(study.register(), read(study.probe.REGISTER))
        self.assertEqual(len(self.proof["history"]), 3)
        for path, results, key in ((FIRST, self.initial, "firstEngine"), (ROOT, self.fixed, "engine")):
            checks, controls = study.metadata(path)
            self.assertEqual(controls["engine"], self.proof["baseline"])
            self.assertEqual(checks["engine"], self.proof[key])
            self.assertEqual(checks["history"], self.proof["history"])
            summary = {k: {i: w for i, w in r.items() if i != "records"} for k, r in results.items()}
            self.assertEqual(_json(summary), (path / "scores.json").read_bytes())
        self.assertEqual((ROOT / "controls.json").read_bytes(), (FIRST / "controls.json").read_bytes())

    def test_exact_delta_and_refusals(self):
        difference = self.proof["difference"]
        self.assertEqual(difference["study"], "paint_columns")
        for name in self.initial:
            if name != difference["study"]:
                self.assertEqual(self.initial[name], self.fixed[name])
        name = difference["study"]
        left, right = (study.load(f, name, study.metadata(f)[0]) for f in (FIRST, ROOT))
        self.assertEqual(left["anchors"], right["anchors"])
        self.assertEqual(left["answers"].keys(), right["answers"].keys())
        raw = sorted(k for k in left["answers"] if left["answers"][k] != right["answers"][k])
        self.assertEqual(raw, difference["raw"])
        changed = []
        for a, b in zip(self.initial[name]["records"], self.fixed[name]["records"], strict=True):
            if a != b:
                self.assertEqual(b, dict(a, after=b["after"]))
                self.assertEqual((a["after"]["outcome"], b["after"]["outcome"]), ("unknown", "exact"))
                changed.append(a["id"])
        self.assertEqual(sorted(changed), difference["scores"])
        self.assertEqual(sorted(changed), raw)
        self.assertEqual(len(raw), 16)
        for measures in self.fixed.values():
            row = measures["total"]
            self.assertEqual(row["regressions"], 0)
            for branch in ("before", "after"):
                self.assertEqual(row[branch]["refused"], row["protection"])
                for key in ("guardFailures", "FN", "missed", "wrong"):
                    self.assertEqual(row[branch][key], 0)

    def test_sql_two_regressions_retained_and_old_questions_replayed(self):
        initial = self.initial["paint_columns"]["total"]
        fixed = self.fixed["paint_columns"]["total"]
        self.assertEqual(initial["before"], fixed["before"])
        for row, numbers in ((initial, (2, 32, 16, 8, 32)), (fixed, (0, 48, 0, 0, 24))):
            before, after = row["before"], row["after"]
            self.assertEqual(row["queue"], dict(before=64, after=64))
            self.assertEqual((before["exact"], before["unknown"], before["FP"], before["pending"]), (6, 42, 21, 45))
            self.assertEqual((row["regressions"], after["exact"], after["unknown"], after["FP"], after["pending"]),
                             numbers)
        earlier = self.fixed["columns_again"]["total"]
        self.assertEqual(earlier["queue"], dict(before=32, after=32))
        self.assertEqual((earlier["before"]["unknown"], earlier["after"]["exact"]), (16, 16))
        self.assertEqual((earlier["before"]["FP"], earlier["after"]["FP"]), (8, 0))

    def test_cpp_limited_to_known_writes(self):
        panel = self.fixed["stencil"]
        self.assertEqual((panel["positions"], panel["targets"]), (548, 36))
        group = panel["total"]
        self.assertEqual((group["regular"], group["protection"]), (24, 12))
        a, b = group["before"], group["after"]
        self.assertEqual((a["unknown"], a["pending"], a["FP"]), (24, 24, 12))
        self.assertEqual((b["exact"], b["unknown"], b["pending"], b["FP"]), (8, 16, 19, 7))
        self.assertEqual(panel["splits"]["heldout"]["after"]["unknown"], 12)
        self.assertEqual(self.fixed["stencil_again"]["total"]["after"]["unknown"], 18)

    def test_boolean_questions_are_supplements_with_overlapping_rows(self):
        group = self.fixed["toggle"]["total"]
        self.assertEqual((group["regular"], group["protection"]), (396, 66))
        self.assertEqual(group["audit"], dict(confirmed=396, guard=66))
        self.assertEqual(group["before"], group["after"])
        self.assertEqual(group["after"]["exact"], 396)
        self.assertEqual(len(study.probe.EXT), 11)
        for number in (570, 571):
            for language in study.probe.EXT:
                item = study.question(number, language)
                self.assertEqual(item["ruleSha256"], digest(ROOT / item["rule"]))
                result = item["evaluation"]
                self.assertEqual((result["auditDisagreement"], result["audited"], result["unconfirmed"]),
                                 (0, 18, 0))
                h = result["heldout"]
                self.assertEqual(h["before"], h["after"])
                r = h["after"]
                self.assertEqual((r["TP"], r["TN"], r["FP"], r["FN"], r["refused"]), (6, 12, 0, 0, 3))

    def test_timing_and_cross_platform_evidence(self):
        data = cost.timings()
        self.assertEqual(_json(data), (ROOT / "timings.json").read_bytes())
        for path, group, engine in ((FIRST, "firstHosts", "firstEngine"), (ROOT, "verifiedHosts", "engine")):
            observed = self.proof[group]
            self.assertEqual([observed[h]["os"] for h in cost.HOSTS], ["Linux", "Linux", "Windows"])
            self.assertEqual(len({observed[h]["sortedSourceSha256"] for h in cost.HOSTS}), 1)
            for h in cost.HOSTS:
                row = observed[h]
                self.assertEqual(row["currentEngineSha256"], self.proof[engine])
                for key, name in (("controls", "controls"), ("answers", "checks"), ("predicates", "predicates")):
                    self.assertEqual(row[key], digest(path / (name + ".json")))
        for h, summary in data.items():
            self.assertEqual(self.proof["verifiedHosts"][h]["timings"], sha256(_json(summary)).hexdigest())
            self.assertEqual(set(summary["sameRequests"]), set(cost.SHARED))
            self.assertEqual(set(summary["differentOptions"]), set(study.probe.SCENARIOS))
            for key, count in (("many", 2048), ("small", 8)):
                group = summary["receipt"]["groups"][key]
                self.assertEqual((group["pairs"], group["records"]), (24, count))
