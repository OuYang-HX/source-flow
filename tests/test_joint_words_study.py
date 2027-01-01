from unittest import TestCase
from evaluation.quality import joint_words_study as study


class JointWordsStudy(TestCase):
    def test_joint_text_and_guards(self):
        scores = study.observations()
        totals = scores["scan"]["totals"]
        self.assertEqual([totals[k] for k in ("candidates","reached","keptOutside","keptAll")],[232,140,92,176])
        for model in study.MODELS:
            for part in scores[model]["splits"].values():
                self.assertEqual((part["exact"],part["guards"],part["guardFailures"]),(56,14,0))
                self.assertEqual((part["tp"],part["tn"],part["wrong"],part["fn"],part["fp"]),(28,28,0,0,0))
