"""Acyclic paths before an expression and guards inside it share input rows."""
from copy import deepcopy
from itertools import product
from unittest import TestCase

from jstring.review_queue import select
from jstring.shape_schema import digest
from tests.test_evaluation_gate import example, fact
from tests.test_evaluation_gate_queue import QUEUE


def page(body,expected=None,term="probe(ink)"):
    code = "def paint(ready, ink):\n    "+body.replace("\n","\n    ")+"\n"
    return example(code,term,scope="function",expected=expected or ["input",0])


BRANCH = "active = ink\nif ready:\n    active = ready\nif active:\n    probe(ink)"


class GateFlow(TestCase):
    def test_one_unchanged_match_in_a_paired_review(self):
        from examples.gate_review import FILE,BEFORE,AFTER,compare
        from tests.test_review_contract import record
        def rows(src):
            return [record(FILE,src.decode(),"Canvas.probe(ink)","paint-observation")]
        self.assertEqual(compare(rows(BEFORE),rows(AFTER)),
                         dict(stableQueued=False,editedQueued=True,reached=[2,3],firstExtra=[False,True]))

    def test_preceding_branch_and_inner_short_circuit(self):
        report = page("if not ready:\n    return False\nreturn ink and probe(ink)")
        f = fact(report)
        self.assertEqual(f["comparison"],"present",f.get("reasons"))
        self.assertEqual((f["arrived"],f["reached"],f["different"]),(2,1,1))
        self.assertEqual(f["firstMissed"],[True,False])
        self.assertTrue(select(report,QUEUE)[0])

    def test_only_require_assignment_on_rows_that_evaluate_the_call(self):
        first = "if ready:\n    active = ink\n"
        yes = page(first+"return ready and probe(active)",term="probe(active)")
        self.assertEqual(fact(yes)["comparison"],"absent",fact(yes)["reasons"])
        self.assertFalse(select(yes,QUEUE)[0])
        missing = page(first+"return ready or probe(active)",term="probe(active)")
        self.assertEqual(fact(missing)["comparison"],"unknown")

    def test_all_binary_choices_in_join_store(self):
        names = ["ready","ink","not ready","not ink"]
        vals = [(a,b,not a,not b) for a,b in product((False,True),repeat=2)]
        for i,j in product(range(4),repeat=2):
            code = f"active = {names[i]}\nif ready:\n    active = {names[j]}\nif active:\n    probe(ink)"
            arrival = [row[j if row[0] else i] for row in vals]
            different = sum(bit!=row[0] for bit,row in zip(arrival,vals))
            f = fact(page(code))
            self.assertEqual(f["comparison"],"present" if different else "absent",f.get("reasons"))
            self.assertEqual((f["reached"],f["different"]),(sum(arrival),different))

    def test_opaque_prefix_repeated_host_and_unrelated_suffix(self):
        for body in ("move()\nprobe(ink)","while ready:\n    probe(ink)",
                     "active = ink\nwhile active or probe(ink):\n    active = False"):
            f = fact(page(body))
            self.assertEqual(f["comparison"],"unknown",body)
        report = page("if ready:\n    probe(ink)\nwhile ink:\n    paintMore()")
        self.assertFalse(select(report,QUEUE)[0])

    def test_queue_replays_local_store(self):
        report = page(BRANCH,["or",["input",0],["input",1]])
        self.assertFalse(select(report,QUEUE)[0])
        for part in ("next","yes","slot","reads","arrival"):
            altered = deepcopy(report)
            f = fact(altered)
            if part=="arrival":
                f["arrived"] = 0
            else:
                row = next(r for r in f["prefix"] if part in r)
                row[part] = [] if part=="reads" else False
            f["evidenceTag"] = digest({k:v for k,v in f.items() if k!="evidenceTag"})
            self.assertTrue(select(altered,QUEUE)[0],part)
