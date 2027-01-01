from unittest import TestCase

from evaluation.quality import member_policy_study, canvas_policy_study, layers


class MemberPolicyPanel(TestCase):
    def test_all_positions_and_preassigned_roles(self):
        evidence = layers.entries()
        for study, lang, counts in ((member_policy_study, "java", (94, 84, 10, 66)),
                                    (canvas_policy_study, "cpp", (36, 36, 0, 24))):
            scores = study.observations()
            scan = scores["scan"]["totals"]
            self.assertEqual(tuple(scan[k] for k in ("candidates", "reached", "keptOutside", "keptAll")), counts)
            for model, cwe in study.MODELS.items():
                self.assertTrue(any(row["contract"] == dict(model=model) for row in evidence[cwe, lang]))
                for split in ("calibration", "heldout"):
                    t = scores[model]["splits"][split]
                    self.assertEqual((t["exact"], t["tp"], t["tn"], t["guards"], t["selected"]), (4, 2, 2, 2, 4))
                    self.assertFalse(sum(t[k] for k in ("missing", "wrong", "unknown", "fn", "fp", "guardFailures")))
