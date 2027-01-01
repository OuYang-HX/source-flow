from unittest import TestCase

from evaluation.quality import view_roles_study as study


class ViewRolesStudy(TestCase):
    def test_saved_observations_and_all_removed_positions(self):
        groups = study.observations()
        for group,expected in (("paths",(3380,3140,750)),("sets",(1470,1390,310))):
            row = groups[group]
            self.assertEqual((row["raw"],row["prior"],row["selected"]),expected)
            self.assertEqual(sum(v for k,v in row.items() if k.startswith("role_")),row["prior"]-row["selected"])
