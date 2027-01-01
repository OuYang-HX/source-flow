from unittest import TestCase

from evaluation.quality import encounter_study as study


class EncounterStudy(TestCase):
    def test_public_disagreement_and_all_lesson_labels_are_preserved(self):
        result = study.observations()
        self.assertEqual(study.observations(study.ROOT/"initial"),result)
        for split in ("calibration","heldout"):
            self.assertEqual(result["lessons"][split], dict(exact=9,protected=4))
        totals = result["changes"]
        self.assertEqual((totals["inputs"],totals["wrong"],totals["unknown"]),(74,1,10))
        self.assertEqual((totals["gained"],totals["lost"]),(1,0))
        self.assertEqual(result["current"]["distinct/alias"],1)
