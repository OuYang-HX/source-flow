from unittest import TestCase
from evaluation.quality import callback_schedule_study as study


class CallbackScheduleStudy(TestCase):
    def test_simultaneous_next_events(self):
        scores = study.observations()
        totals = scores["scan"]["totals"]
        self.assertEqual([totals[k] for k in ("candidates","reached","keptOutside","keptAll")],[5360,400,4960,5200])
        for model in study.MODELS:
            for part in scores[model]["splits"].values():
                self.assertEqual((part["exact"],part["guards"],part["guardFailures"]),(80,20,0))
                self.assertEqual((part["tp"],part["tn"],part["wrong"],part["fn"],part["fp"]),(40,40,0,0,0))
