from copy import deepcopy
from itertools import product
from unittest import TestCase
from unittest.mock import patch

from evaluation.quality import word_cost_study as study
from evaluation.quality.scaling import read
from tests.test_word_conditions import ANY,QUEUE,page,result,select


class WordProjection(TestCase):
    def test_combined_state_and_projected_state_agree(self):
        conditions = ('x=="a" or y=="~"', 'x.startswith("a") and not y.endswith("~")',
                      '"~" not in x or "a" in y')
        for table in ([[1,0],[0,1]], [[1,0],[1,1]], [[1,0],[0,0]], [[0,1],[1,0]]):
            options = dict(ANY,transitions=table)
            for test,body in product(conditions,("x,y","x,y,x","x,y,x,y")):
                args = test,"draw("+body+")"
                new = page(*args,options=options)
                with patch("jstring.word_projection.plan",return_value=None):
                    full = page(*args,options=options)
                a,b = map(result,(new,full))
                self.assertTrue(a["complete"] and b["complete"],(test,body,table))
                self.assertGreater(a["projectedStates"],0)
                self.assertEqual(a["outcomes"],b["outcomes"])
                self.assertEqual(bool(select(new,QUEUE)[0]),bool(select(full,QUEUE)[0]))

    def test_copied_slots_and_shared_guard_reads(self):
        r = page('x=="a" or y=="a"',"draw(x,y)","def enter(word): paint(word,word)\n")
        f = result(r)
        self.assertEqual(f["outcomes"],["never"])
        self.assertIn("projectedStates",f)
        self.assertFalse(select(r,QUEUE)[0])
        forged = deepcopy(r)
        result(forged)["projectedStates"] = True
        self.assertTrue(select(forged,QUEUE)[0])
        # A test on a concatenated caller expression still uses the full effect.
        r = page('x=="a~"',"draw(x)",'def enter(t): paint(t+"~","")\n')
        self.assertNotIn("projectedStates",result(r))
        self.assertEqual(result(r)["outcomes"],["always"])

    def test_conditioned_relations_do_not_expand_unused_transforms(self):
        r = page('x=="abcdef" and y=="uvwxyz"',"draw(x,y)")
        f = result(r)
        self.assertEqual((f["combinations"],f["feasible"],f["transformations"]),(4,1,0))
        self.assertEqual(f["outcomes"],["never"])
        self.assertFalse(select(r,QUEUE)[0])

    def test_cost_study(self):
        obs = study.observations()
        answers = [read(study.ROOT/("linux-"+s+".json"))["answers"] for s in ("before","after")]
        self.assertEqual(answers[0]["reference"],answers[1]["reference"])
        for group,n in (("short",28),("long",98)):
            before,after = obs["before"][group],obs["after"][group]
            self.assertEqual(before["U"],n)
            self.assertEqual((after["E"],after["G"],after["kept"]),(112,28,84))
            self.assertEqual((after["TP"],after["TN"],after["FP"],after["FN"]),(56,56,0,0))
            self.assertEqual(after["lostGuard"]+before["lostGuard"],0)
