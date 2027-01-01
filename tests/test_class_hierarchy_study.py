from unittest import TestCase

from evaluation.quality import class_chart_study, virtual_class_study, virtual_classes_public as public
from evaluation.quality.scaling import HERE, digest, read


class ClassStudies(TestCase):
    def test_replay_both_splits_and_unlabelled_positions(self):
        for study,n,hits in ((class_chart_study,7,(854,140,714,798)),(virtual_class_study,1,(37,30,7,25))):
            scores = study.observations()
            total = scores["scan"]["totals"]
            self.assertEqual(tuple(total[k] for k in ("candidates","reached","unlabelled","keptAll")),hits)
            for model in study.MODELS:
                for split in scores[model]["splits"].values():
                    self.assertEqual((split["exact"],split["guards"],split["guardFailures"]),(4*n,n,0))
                    self.assertEqual((split["tp"],split["fp"],split["fn"],split["tn"]),(2*n,0,0,2*n))
            self.assertEqual(len(read(study.ROOT/"layer.json")),n*len(study.MODELS))

    def test_public_denominator_and_separate_readings(self):
        path = HERE/"results"/"virtual_classes_public"/"flat.json"
        self.assertEqual(digest(path),"e5472b7ac2a623ee668ffddaa8eff4ff7f4a334bb841052997a105cf205e162e")
        data = read(path)
        self.assertEqual(data["source"],public.SHA)
        for key,report in data["results"].items():
            self.assertEqual(len(report["rows"]),37)
            counts = public.grade(report["rows"],data["labels"])
            self.assertEqual(counts,report["counts"])
            self.assertEqual((counts["warning"],counts["forbidden"],counts["retained"]),(24,4,28))
            self.assertEqual(counts["warningUnknown"],24 if key=="whole" else 8)
            self.assertEqual(counts["forbiddenUnknown"],4)
            self.assertEqual((counts["missedWarning"],counts["unsafeUnknown"]),(0,0))
