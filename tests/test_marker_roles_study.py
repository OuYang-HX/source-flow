"""Recheck every archived hit and the unchanged prior labelled decisions."""
from collections import Counter
from unittest import TestCase

from evaluation.quality import marker_roles_study as study


class RoleRoutingStudy(TestCase):
    def test_role_only_routing_is_separate_from_state_answers(self):
        result = study.observations()
        total = sum(result.values(), Counter())
        self.assertEqual((total["pages"],total["total"],total["old"],total["selected"]),
                         (1200,5190,4790,1630))
        for key in ("present","absent","unknown"):
            self.assertEqual(total["label_"+key],400)
        self.assertEqual(total["other"],830)
        self.assertEqual(sum(v for k,v in total.items() if k.startswith("support_")),3160)
        self.assertEqual((total["oldSent"], total["newSent"]), (2355015,1095075))
