"""Offline grading and cost receipts for call-site provenance."""
from statistics import median
from unittest import TestCase

from evaluation.quality import passage_study as study


class PassageStudy(TestCase):
    def test_replay_has_fixed_denominators_and_no_lost_answers(self):
        results = study.observations()
        self.assertEqual(set(results), {"passage", "border", "stencil", "charcoal"})
        for name, expected in (("passage", (32, 12, 12, 32)), ("border", (18, 6, 4, 5)),
                               ("stencil", (24, 12, 24, 24)), ("charcoal", (24, 12, 24, 24))):
            self.assertEqual(results[name]["failures"], [])
            row = results[name]["total"]
            self.assertEqual((row["regular"], row["guards"], row["before_exact"], row["after_exact"]), expected)
            self.assertEqual(row["after_refused"], row["guards"])
            self.assertEqual(row["after_fn"] + row["after_wrong"] + row["regressions"], 0)
        for split in results["passage"]["splits"].values():
            self.assertEqual((split["after_exact"], split["after_refused"], split["gains"]), (16, 6, 10))

    def test_timings_and_initial_capture(self):
        folder = study.ROOT
        checks = study.read(folder / "checks.json")
        initial = study.read(folder / "initial-checks.json")
        self.assertEqual(checks["registration"], initial["registration"])
        for name, item in checks["panels"].items():
            prior = initial["panels"][name]
            self.assertEqual(prior["scores"], item["scores"])
            if prior["raw"] != item["raw"]:
                packet = study.branch_probe.load(folder / ("initial-" + name + ".json.gz"), prior["raw"])
                self.assertEqual(study.atlas._hash(study.score(name, packet)), prior["scores"])
        for platform in ("linux", "windows"):
            data = study.read(folder / (platform + ".json"))
            self.assertEqual((data["engine"], data["inputs"]), (checks["engine"], checks["registration"]["cases"]))
            for arm in study.MODELS:
                times = data["ns"][arm]
                self.assertEqual(len(times), 6)
                self.assertTrue(all(type(t) is int and t > 0 for t in times))
                self.assertEqual(data["medianNs"][arm], median(times))
