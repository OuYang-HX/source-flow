"""Cross-host measurements and a current replay of both entry distributions."""
from unittest import TestCase
from evaluation.quality import visit_batch
from evaluation.quality.atlas import _hash
from evaluation.quality.scaling import read


class VisitBatch(TestCase):
    def test_saved_samples_and_current_ordered_answers(self):
        timings = visit_batch.observations()
        self.assertEqual(set(timings),{"linux","windows"})
        previous = read(visit_batch.ROOT/"linux-before.json")
        for key,(spec,run) in visit_batch.workloads().items():
            self.assertEqual(len(spec["requests"]),16)
            self.assertEqual(previous["answers"][key],_hash(run()))
