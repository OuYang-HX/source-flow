from unittest import TestCase
from evaluation.quality import entry_batch as study


class EntryBatchStudy(TestCase):
    def test_frozen_full_answers_on_both_hosts(self):
        results = study.observations()
        self.assertEqual(set(results),{"linux","windows"})
        self.assertEqual(len(study.workloads()),6)
        for host in results.values():
            self.assertEqual(host.keys(),study.workloads().keys())
            for pair in host.values():
                self.assertEqual(len(pair),2)
                self.assertTrue(all(v>0 for v in pair))
