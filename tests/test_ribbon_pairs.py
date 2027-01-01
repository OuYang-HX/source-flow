from unittest import TestCase
from evaluation.quality import ribbon_pairs as study


class RibbonRevisionTest(TestCase):
    def test_known_pairs_and_protected_questions(self):
        linux = study.read(study.ROOT/"checks.json")
        windows = study.read(study.ROOT/"windows.json")
        for key in ("engine","registration","scores","raw"):
            self.assertEqual(linux[key],windows[key])
        scores = study.observations()
        text, shape = scores["text"], scores["shape"]
        self.assertEqual((text["pairs"], text["selected"], text["outside"]), (1100,1100,400))
        self.assertEqual((shape["pairs"],shape["selected"],shape["outside"]), (1100,680,400))
        self.assertEqual((shape["tp"],shape["tn"],shape["guards"],shape["exact"]), (460,420,220,880))
        self.assertEqual(text["fp"],420)
        for name,group in scores.items():
            self.assertFalse(sum(group[k] for k in ("guardFailures","wrong","unpaired","unknown","fn")))
            if name.startswith("shape-"):
                self.assertEqual(group["fp"],0)
                self.assertEqual(group["selected"],80 if name=="shape-sql" else 60)
        self.assertGreater(text["nonemptyBytes"], shape["nonemptyBytes"])
