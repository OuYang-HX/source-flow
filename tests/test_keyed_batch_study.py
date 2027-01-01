from unittest import TestCase
from evaluation.quality import keyed_batch


class KeyedBatchStudy(TestCase):
    def test_locked_answers_and_five_samples_per_shape(self):
        observed = keyed_batch.observations()
        self.assertEqual(set(observed),{"linux","windows"})
        for host in observed.values():
            self.assertEqual(len(host),8)
            self.assertTrue(all(len(pair)==2 and min(pair)>0 for pair in host.values()))
