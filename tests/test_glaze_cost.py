"""Cost integrity on explicitly selected arithmetic and drawing examples."""
from copy import deepcopy
import unittest

from evaluation.quality import glaze_cost as cost


class GlazeCost(unittest.TestCase):
    def test_registered_answers(self):
        ref = cost._axis()
        result = cost._trial(ref, "ns")
        self.assertEqual(result["answers"], cost._digest([r["answer"] for r in ref["rows"]]))
        self.assertEqual(len(ref["rows"]), 280)
        self.assertEqual(result["answers"], "d6b8c65effe9ee058be3a87dbcf1d413b099ebacf1fe87d1cc2f92d143e550d5")

    def test_repeated_projections_and_review_shapes(self):
        for job in (cost._projection(1), cost._projection(17), cost._deletion(0, 5),
                    cost._deletion(1, 5), cost._deletion(5, 5)):
            a = cost._trial(job, "ns")
            b = cost._trial(job, "peakBytes")
            self.assertEqual(a["answers"], b["answers"])
            self.assertTrue(all(sample[key] > 0 for sample in (a, b) for key in ("first", "repeat")))

    def test_paired_schedule(self):
        engines = dict(before="a"*64, after="b"*64)
        jobs = [cost._deletion(1, 3)]
        names = [j["id"] for j in jobs]
        trials = [dict(m, answers="c"*64, work=cost._digest(jobs[0]), engine=engines[m["arm"]],
                       first=10, repeat=20) for m in cost._schedule(names)]
        data = dict(work=cost._digest(jobs), engines=engines, trials=trials)
        outputs, groups = cost._validate(jobs, data, engines)
        self.assertEqual(outputs, {names[0]: "c"*64})
        self.assertEqual(groups[names[0]]["ns"]["repeat"]["pairedRatios"], [1]*12)
        for field, changed in (("answers", "f"*64), ("first", True), ("pair", -1),
                               ("metric", "cpu"), ("engine", engines["after"]), ("work", "d"*64)):
            bad = deepcopy(data)
            bad["trials"][0][field] = changed
            with self.assertRaises(ValueError):
                cost._validate(jobs, bad, engines)
