from unittest import TestCase
from evaluation.quality import writer_words_study as study


class WriterLanguageStudy(TestCase):
    def test_original_labels_across_two_local_calls(self):
        outcome = study.observations()
        for group in ("calibration","heldout"):
            self.assertEqual(outcome["before"][group],dict(U=96,kept=144,TP=48,FP=48,G=48))
            self.assertEqual(outcome["after"][group],dict(E=96,kept=96,TP=48,TN=48,G=48))
