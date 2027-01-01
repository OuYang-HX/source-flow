from unittest import TestCase

from evaluation.quality import method_lessons as study


class ClassroomAudit(TestCase):
    def test_reproduce_profiles_and_all_predictions(self):
        stamp = study.read(study.ROOT / "checks.json")
        self.assertEqual(stamp["raw"], "6a28540c349e57027ded65d456ab87e0e3925b641a811d0b30eec0c4032d8756")
        rows = study.observations()
        self.assertEqual(rows["totals"]["declared"], 1897)
        self.assertEqual(rows["totals"]["unlabelled"], 654)
        self.assertEqual(rows["totals"]["outsideCohort"], 415)
        self.assertEqual(len(rows["byRole"]), 15)
        all_rows = rows["overall"]
        self.assertEqual(all_rows["direct"], dict(tp=38, fn=272, tn=518))
        self.assertEqual(all_rows["evidence"], dict(tp=254, fp=30, tn=488, fn=56))
        self.assertEqual(all_rows["added"], all_rows["evidence"])
        self.assertEqual(all_rows["review"], dict(tp=276, fp=62, tn=456, fn=34))
        self.assertEqual(all_rows["anyEvent"], dict(tp=310, fp=516, tn=2))
        self.assertEqual(all_rows["anyReview"], all_rows["anyEvent"])
        for item in [rows["byRole"], rows["splits"]]:
            for mode in ("evidence", "direct", "added", "review", "anyEvent", "anyReview"):
                combined = sum((r[mode] for r in item.values()), study.Counter())
                self.assertEqual(combined, all_rows[mode])

    def test_incomplete_or_unregistered_answers_are_rejected(self):
        for tag, points, status in [("extra", [[0, 1]], "solved"), ("condition", [[1, 3]], "solved"),
                                    ("emptyCatch", [[0, 5]], "solved"), ("genericThrow", [[2, 4]], "exhausted")]:
            row = dict(status=status, marks=[[tag, points]], conditions=[])
            with self.subTest(tag=tag), self.assertRaises(ValueError):
                study._row(row, 0, 4)
