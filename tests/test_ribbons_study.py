from collections import Counter
from unittest import TestCase

from evaluation.quality import ribbons_study as study
from evaluation.quality.scaling import digest


class RibbonLedger(TestCase):
    def test_fixed_questions_and_answers(self):
        data = study.observations()
        self.assertEqual(digest(study.ROOT/"layer.json"), "1ada8dd0077abb7742b65ec8cd740bd07c96ac66a8ecc6e247165cc9c9fd0e77")
        scan = data["scan"]["totals"]
        self.assertEqual((scan["inputs"], scan["reached"], scan["candidates"], scan["unlabelled"]),
                         (840, 840, 1120, 280))
        for model in study.MODELS:
            self.assertEqual(len(data[model]["cells"]), 7)
            for cell in data[model]["cells"].values():
                for split in ("calibration", "heldout"):
                    counts = Counter(cell[split])
                    self.assertEqual(tuple(counts[k] for k in
                                           ("regular","guards","tp","tn","exact","selected","plain_fp")),
                                     (4, 2, 2, 2, 4, 4, 2))
                    self.assertFalse(sum(counts[k] for k in
                                         ("missing","guardFailures","wrong","unknown","fp","fn","plain_fn")))
