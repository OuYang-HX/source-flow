"""Protocol tests use only synthetic responses. The transport test needs no scanner."""
from collections import Counter
from copy import deepcopy
from itertools import combinations
import unittest

from evaluation.quality import order_exercises as ex


def _mock(q, y):
    result = dict(kind="interleavings")
    if y["group"] == "unsupported":
        result.update(complete=False, reasons=["outside the finite model"], assumptions=[], lanes=[],
                      status="unknown", order="unknown", initial=[], witnesses=[], waiting=[])
    else:
        model = y["book"]
        request = q["contract"]
        lanes = [[dict(**ex._position(q,i,step),block=j+2,action=step["action"])
                  for j,step in enumerate(seq)] for i,seq in enumerate(request["lanes"])]
        result.update(complete=True, reasons=[], assumptions=["explicit hypothetical steps"],
                      initial=request["initial"], lanes=lanes,
                      target=lanes[0][ex._lane_indices(q["sites"][0],q["site"])],
                      peer=lanes[1][ex._lane_indices(q["sites"][1],request["peer"])],
                      witnesses=model["maximal"], waiting=model["temporary"],
                      **{key:model[key] for key in ("states","transitions","order","status")})
    return deepcopy(dict(**ex._position(q,0,q["site"]), facts={"interleavings":result}))


class OrderExerciseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        questions, labels = ex.freeze()
        cls.pairs = list(zip(questions, labels, strict=True))

    def test_registration_is_reproducible(self):
        self.assertEqual(ex.preregistration(),ex.FROZEN)
        self.assertEqual(Counter(y["group"] for _,y in self.pairs),
                         {"label":220,"unsupported":70,"premise":30})
        self.assertEqual(Counter((y["cwe"],y["changed"]) for _,y in self.pairs if y["group"]=="label"),
                         {(833,True):60,(833,False):80,(820,True):40,(820,False):40})
        self.assertEqual(len({ex._hash(q["files"]) for q,_ in self.pairs}),180)

    def test_all_reference_witnesses_replay(self):
        for q,y in self.pairs:
            result=ex._grade(q,y,_mock(q,y))
            self.assertIs(result["value"],y.get("changed"))
            if y["group"]=="premise":
                self.assertEqual(result["status"],"outside")
            if y["group"]=="unsupported":
                self.assertEqual(result["status"],"guarded")

    def test_retired_holder_and_temporary_wait_are_distinct(self):
        pending=[]
        mutual=[]
        for q,y in self.pairs:
            if y.get("cwe")!=833:
                continue
            check=ex._grade(q,y,_mock(q,y))
            raw=check["trace"]
            if raw["singleFinished"]:
                self.assertFalse(check["value"])
                pending.append(y["book"]["status"])
            if raw["mutual"]:
                self.assertTrue(check["value"])
                self.assertEqual(raw["mutual"]["blocked"],[1,2])
                mutual.append(y["book"]["status"])
        self.assertEqual(Counter(pending),{"mixed":10,"blocked":10})
        self.assertEqual(Counter(mutual),{"mixed":40,"blocked":20})

    def test_opposite_orders_are_not_an_overlap_witness(self):
        q,y=next((q,y) for q,y in self.pairs if y.get("cwe")==820 and y["changed"])
        answer=_mock(q,y)
        model=answer["facts"]["interleavings"]
        for item in model["witnesses"]:
            item["schedule"]=[1,1,2,2] if item["order"]=="before" else [2,2,1,1]
        result=ex._grade(q,y,answer)
        self.assertIsNone(result["value"])
        self.assertIsNone(result["trace"]["overlap"])
        self.assertEqual(result["status"],"unproven")

    def test_board_intervals_require_shared_ownership(self):
        q,y=next((q,y) for q,y in self.pairs if y.get("cwe")==820 and not y["changed"])
        result=ex._grade(q,y,_mock(q,y))
        self.assertFalse(result["value"])
        self.assertEqual(result["trace"]["sharedTickets"],[1])
        self.assertIsNone(result["trace"]["overlap"])
        answer=_mock(q,y)
        answer["facts"]["interleavings"]["waiting"]=[]
        with self.assertRaises(ValueError):
            ex.grade(q,y,answer)

    def test_illegal_or_incomplete_proof_is_not_a_decision(self):
        q,y=self.pairs[0]
        for change in ("identity","truncated","bad-take","holder"):
            answer=_mock(q,y)
            result=answer["facts"]["interleavings"]
            if change=="identity":
                result["lanes"][1][0]["file"]="Another.java"
            elif change=="truncated":
                result["witnesses"].pop()
            elif change=="bad-take":
                result["witnesses"][0]["schedule"]=[1,1]
            else:
                result["witnesses"][0]["owners"].reverse()
            self.assertEqual(ex._safe_grade(q,y,answer)["status"],"invalid")

    def test_no_claim_left_on_unknown(self):
        q,y=self.pairs[-1]
        answer=_mock(q,y)
        answer["facts"]["interleavings"]["states"]=1
        self.assertEqual(ex._safe_grade(q,y,answer)["status"],"invalid")

    def test_prefix_counts_against_order_words(self):
        for plan in ex._plans():
            if not plan.end or plan.initial:
                continue
            left,right=map(len,plan.actions)
            words=overlaps=0
            for slots in combinations(range(left+right),left):
                words+=1
                p=[0,0]
                shared=False
                for t in range(left+right):
                    p[int(t not in slots)]+=1
                    shared |= all(plan.anchors[i]<p[i]<=plan.end[i] for i in (0,1))
                overlaps+=shared
            label=ex._reference(plan)
            self.assertEqual(label["paths"]["maximal"],words)
            self.assertTrue(0<overlaps<words)

    def test_all_offsets_are_call_bytes(self):
        cases,_=ex.population([q for q,_ in self.pairs])
        for _,source,required in cases.values():
            for rule,lo,hi in required:
                self.assertIn(rule,ex.SELECTORS)
                self.assertRegex(source.encode()[lo:hi].decode(),r"^dot(?:Pair|Left|Right)\(\)$")


class ReleasedTransportTests(unittest.TestCase):
    def test_missed_exact_span_is_retained(self):
        questions,labels=ex.freeze()
        sources,members=ex.population(questions)
        hits={k:deepcopy(v[2]) for k,v in sources.items()}
        answers={q["id"]:_mock(q,y) for q,y in zip(questions,labels,strict=True)}
        additions,totals=ex.tally(answers,hits)
        self.assertEqual(len(additions),20)
        self.assertEqual(totals["grades"]["conditional"],220)
        selected=members[questions[0]["id"]][0]
        file=next(k for k,v in sources.items() if v[0]==selected)
        hits[file][0][1]+=1
        _,partial=ex.tally(answers,hits)
        self.assertEqual(partial["transport"]["totals"]["reached"],1169)
        self.assertEqual(partial["transport"]["totals"]["unlabelled"],1)
        self.assertTrue(partial["grades"]["unknown"])
        self.assertTrue(partial["transfers"][file]["missed"])
        self.assertFalse(partial["details"][questions[0]["id"]]["aligned"])


if __name__=="__main__":
    unittest.main()
