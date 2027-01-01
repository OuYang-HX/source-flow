from unittest import TestCase
from evaluation.quality import completion_heap_study as study


class TransferRegression(TestCase):
    def test_frozen_alias_results_keep_conflicts_and_unreachable(self):
        data = study.observations()
        public = data["public"]
        self.assertEqual((public["inputs"], public["gained"], public["lost"],public["unreached"]),
                         (74,2,1,3))
        self.assertEqual((public["wrong"],public["conflicts"],public["standaloneWrong"],public["unknown"]),
                         (0,1,1,12))
        for split in ("calibration", "heldout"):
            self.assertEqual(dict(data["lessons"][split]),dict(exact=10,protected=4))
        self.assertEqual(data["matrices"]["completion"]["alias/distinct"],1)
        self.assertEqual(data["matrices"]["combined"]["distinct/distinct"],38)
        self.assertEqual(data["matrices"]["combined"]["alias/alias"],24)
