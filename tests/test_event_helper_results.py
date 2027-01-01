from unittest import TestCase
from evaluation.quality import event_helpers_study as study


class EventHelperResults(TestCase):
    def test_inputs_and_per_position_platform_parity(self):
        data = study.observations()
        for style in study.STYLES:
            self.assertEqual(data["before"][style],dict(U=720,TP=360,FP=360,G=360,kept=1080))
            self.assertEqual(data["after"][style],dict(E=720,TP=360,TN=360,G=360,kept=720))
