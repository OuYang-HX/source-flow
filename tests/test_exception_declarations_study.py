from unittest import TestCase

from evaluation.quality import exception_declarations_study as study


class ExceptionDeclarationsStudy(TestCase):
    def test_both_declaration_roles_and_each_split(self):
        scores = study.observations()
        scan = scores["scan"]["totals"]
        self.assertEqual([scan[k] for k in ("candidates", "reached", "keptOutside", "keptAll")], [60,60,0,36])
        for kind, size in (("catch",2), ("throws",1)):
            for part in scores[kind]["splits"].values():
                self.assertEqual((part["exact"], part["tp"], part["tn"]), (8*size, 4*size, 4*size))
                self.assertEqual((part["guards"],part["guardFailures"]), (2*size,0))
                self.assertEqual((part["wrong"],part["fp"],part["fn"]), (0,0,0))
