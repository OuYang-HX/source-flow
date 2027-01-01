from collections import Counter
from unittest import TestCase

from evaluation.quality import inventory_roles_study as study


class RoleArchive(TestCase):
    def test_frozen_queues_and_identical_decisions_with_shared_checks(self):
        rows = study.observations()
        totals = sum(rows.values(), Counter())
        self.assertEqual((totals["total"],totals["old"],totals["selected"]), (7780,7100,2850))
        self.assertEqual((totals["supporting"],totals["unlabelledKept"],totals["unlabelledAnswered"]),
                         (4250,1730,120))
        for name in ("label_present","label_absent","label_unknown"):
            self.assertEqual(totals[name],560)
        original, shared = (study.read(study.ROOT/name) for name in ("checks.json","shared.json"))
        self.assertNotEqual(original["engine"],shared["engine"])
        for k in ("registration","raw","counts"):
            self.assertEqual(original[k],shared[k])
