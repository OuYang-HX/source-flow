from unittest import TestCase

from evaluation.quality import length_words_study as study


class LengthWordStudy(TestCase):
    def test_all_admitted_words_and_held_out_returns(self):
        result = study.observations()
        scan = result["scan"]["totals"]
        self.assertEqual([scan[k] for k in ("candidates","reached","keptOutside","keptAll")],
                         [832,280,552,739])
        for mode in study.MODELS:
            for split in ("calibration","heldout"):
                group = result[mode]["splits"][split]
                keys = ("inputs","exact","tp","tn","guards","unknown","fn","fp","guardFailures")
                tp = 28 if mode=="edge" else 40 if split=="calibration" else 35
                self.assertEqual([group[k] for k in keys],[70,56,tp,56-tp,14,0,0,0,0])
