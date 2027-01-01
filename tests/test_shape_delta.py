from unittest import TestCase

from evaluation.quality import shape_delta as delta
from evaluation.quality.scaling import HERE


class ValueDelta(TestCase):
    def test_keep_all_votes_and_failed_candidate(self):
        root = HERE/"results"/"shape_equality"
        a,linux = delta.observations(root)
        b,windows = delta.observations(root/"windows")
        rejected,_ = delta.observations(root/"rejected")
        self.assertEqual(a["new"],"48286928f84d082ad4598ddb565ebca48fcebb5c85143bd4b84f688ffffe8581")
        self.assertEqual(b["new"],"f8c374217c7b7f44e281ffb348ea6f25d21cc4e66ed3aa37aa93e58e915126dc")
        self.assertEqual(rejected["new"],"c130cf5e9b6f99eb7de074267fc3b95c767ada7fbaf8d36cff964a2628dba6ae")
        self.assertEqual(linux["families"],windows["families"])
        self.assertEqual(linux["engine"],windows["engine"])
        self.assertEqual(a["changes"],b["changes"])
        for ext in ("js","py"):
            self.assertEqual(rejected["changes"][ext]["newMiss"],6)
            self.assertEqual(a["changes"][ext],dict(changed=456,gained=456,lost=0,newWrong=0,newMiss=0,
                                                   newFalsePositive=0,lostUnknown=0))
