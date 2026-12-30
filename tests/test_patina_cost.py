"""Freeze the workload, the role distinction and the pending-only control."""
from unittest import TestCase

from evaluation.quality import patina_cost as cost


class PatinaCost(TestCase):
    def test_layouts_and_default_are_distinct(self):
        jobs = cost._jobs()
        self.assertEqual([j["id"] for j in jobs],
                         ["default", "state", "all", "ir", "points", "roles", "chain/py", "chain/java"])
        self.assertIsNone(jobs[0]["facts"])
        self.assertEqual(jobs[1], dict(jobs[0], id="state", facts="state"))
        self.assertEqual([j["count"] for j in jobs], [100, 100, 24, 100, 40, 40, 24, 24])
        for job in jobs:
            self.assertEqual(sum(a != b for a,b in zip(job["before"], job["after"], strict=True)), 1)
        self.assertEqual(jobs[5], dict(jobs[4], mode="roles", id="roles"))
        self.assertEqual(jobs, cost._jobs())

    def test_role_only_affects_the_rule_id(self):
        case = cost._jobs()[4]
        for rev in ("before", "after"):
            a = cost._records(case["file"], case[rev])
            b = cost._records(case["file"], case[rev], roles=True)
            self.assertEqual(len(a), 80)
            self.assertEqual([r["ruleId"] for r in b], ["definition", "read"]*40)
            self.assertEqual(a, [dict(c, ruleId="draw") for c in b])

    def test_pair_and_complete_reports(self):
        for job in cost._jobs():
            with self.subTest(job=job["id"]):
                self.assertEqual(len(cost._trial(job, "ns")["answers"]), 64)

    def test_changed_inventory_is_rejected(self):
        job = cost._layout("test", n=4)
        self.assertEqual(cost._trial(job, "peakBytes")["answers"], cost._trial(job, "ns")["answers"])
        with self.assertRaisesRegex(ValueError, "missing units"):
            cost._trial(dict(job, count=3), "ns")
        with self.assertRaisesRegex(ValueError, "suppression"):
            cost._trial(dict(job, after=job["before"]), "ns")
