from unittest import TestCase
from evaluation.quality import view_helpers_study as study


class ViewHelpersComparison(TestCase):
    def test_same_questions_both_platforms(self):
        result = study.observations()
        for style in ("one","nested"):
            old,new = (result[p][style] for p in ("before","after"))
            self.assertEqual((old["regular"],old["unknown"],old["selected"]),(380,380,560))
            self.assertEqual((new["exact"],new["tp"],new["tn"],new["selected"]),(380,190,190,370))
            for row in (old,new):
                self.assertEqual((row["guards"],row["guardFailures"]),(180,0))
