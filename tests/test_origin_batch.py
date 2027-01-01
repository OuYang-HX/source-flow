"""No timing gates. Verify workload identity and cross-platform answer hashes."""
from unittest import TestCase

from evaluation.quality import origin_batch as study


class OriginBatch(TestCase):
    def test_measurement_inputs_and_both_platforms(self):
        obs = study.observations()
        self.assertEqual(study.COUNT,96)
        self.assertEqual(set(obs),{"windows","linux"})
        for result in obs.values():
            self.assertEqual(set(result),set(study.NAMES))
        ref = study.read(study.ROOT/"linux-before.json")
        self.assertEqual(ref["engine"],"b324c3dfcddc2d7b4e579cff7e1947e2d8e1cf65f998517a05c83b806476721c")
        self.assertEqual(ref["answers"]["paired"],"5d40032b355f899ef0a34154c055b1037dee59a90d9dca62be20505ba61bafb2")
