from unittest import TestCase

from evaluation.quality import overlap_study as study


class OverlapReports(TestCase):
    def test_keep_snapshots_grouped_reports_and_pages(self):
        samples = study.observations()
        self.assertEqual(len(samples),4)
        for row in samples.values():
            self.assertEqual(set(row),{"objects-overlap","objects-separate","text-overlap","text-separate"})
        prior = study.read(study.ROOT/"linux-before.json")
        self.assertEqual(prior["engine"],"3284a5edf7b8c6891443e1d73321273ec37e5222ba843cea88cd1b795a7d3585")
        after = study.read(study.ROOT/"linux-after.json")
        self.assertEqual(after["engine"],"c1c04e73e74368dee2a219356823dfda3e4e78062abad8a65aeb75250450970b")
        for key,case in prior["results"].items():
            kind,mode = key.split("-")
            work = study.case(kind,mode=="overlap")
            self.assertEqual(study.register(work),case["inputs"])
            self.assertEqual(sum(case["counts"].values()),192 if mode=="overlap" else 48)
            self.assertGreater(case["counts"]["unknown"],0)
            self.assertEqual(study._hash(study.together(work)),
                             {"report":case["report"],"pages":case["pages"]})
