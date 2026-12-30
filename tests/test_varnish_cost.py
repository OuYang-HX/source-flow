"""The performance check includes all registered answers and rejection paths."""
from copy import deepcopy
from unittest import TestCase

from evaluation.quality import varnish_cost as cost


class ComponentTiming(TestCase):
    def test_fixed_workload(self):
        batch = cost._jobs()
        self.assertEqual([j["id"] for j in batch], ["registered/448", "local/1", "local/64",
                                                    "repeated/64", "helpers/32", "choices/32", "unsupported/32"])
        panel = batch[0]
        self.assertEqual(len(panel["views"]), 448)
        self.assertEqual(len({r["label"] for r in panel["views"]}), 448)
        for job, expected in zip(batch[1:], [1, 64, 1, 32, 1, 1], strict=True):
            queries = job["views"][0]["rows"]
            self.assertEqual(len({r["start"] for r in queries}), expected)
            self.assertEqual(len({id(r["options"]) for r in queries}), len(queries))
        self.assertEqual(batch, cost._jobs())

    def test_compare_only_shared_workloads(self):
        shared = cost._shared()
        self.assertEqual([j["id"] for j in shared], ["registered/448", "local/1", "local/64",
                                                     "repeated/64", "unsupported/32"])
        for job in cost._jobs()[4:6]:
            self.assertEqual(cost._trial(job, "ns")["answers"], cost._trial(job, "ns")["answers"])

    def test_answer_and_rejection_tampering(self):
        one = deepcopy(cost._registered())
        one["views"] = one["views"][:1]
        self.assertEqual(cost._trial(one, "ns")["answers"], cost._trial(one, "peakBytes")["answers"])
        one["views"][0]["rows"][0]["digest"] = "0"*64
        with self.assertRaisesRegex(ValueError, "registered answer"):
            cost._trial(one, "ns")
        rejected = cost._jobs()[-1]
        rejected["views"][0]["rows"][0]["status"] = "solved"
        with self.assertRaisesRegex(ValueError, "answer or refusal"):
            cost._trial(rejected, "ns")
