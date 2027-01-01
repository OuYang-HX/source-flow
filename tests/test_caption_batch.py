from unittest import TestCase

from evaluation.quality import caption_batch as suite
from evaluation.quality.scaling import read


class CaptionBatch(TestCase):
    def test_all_decisions_are_preserved(self):
        times = suite.observations()
        self.assertEqual(set(times),{"linux","windows"})
        for groups in times.values():
            self.assertEqual(len(groups),6)
        for version,stamp in (("before","265fc87b87bb4b8177049b37df0f464350240dc21c97ffd7c27b2bf02637112e"),
                              ("after","0e9a0ddcb3522c028373afb8aa58287fc85680962ef2d0353c0b1b3274ee680a")):
            record = read(suite.ROOT/f"linux-{version}.json")
            self.assertEqual(record["engine"],stamp)
            for key,(inputs,_) in suite.workloads().items():
                self.assertEqual(len(inputs[2]),18)
                self.assertEqual(len(inputs[1]),1 if key.endswith("-shared") else 18)
