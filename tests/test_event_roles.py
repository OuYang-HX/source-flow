from copy import deepcopy
from unittest import TestCase

from evaluation.quality import event_roles_study
from jstring.review import review
from jstring.review_queue import select
from tests.test_event_requirement import FACT, FILE, MODEL, QUEUE, canvas, record


ROLE = "event-observations"
OPTIONS = dict(MODEL,classify="markers")


def analyze(body, marks, *, before=None, opts=OPTIONS):
    after = canvas(body)
    def points(src):
        return [record(FILE,src,s) for s in marks]
    prior = canvas(before) if before is not None else None
    return review({FILE:prior.encode()} if prior else None,{FILE:after.encode()},points(after),
                  before_records=points(prior) if prior else None,whole_match=True,facts=FACT,contract=opts)


def fact(item):
    return item["after"]["facts"][FACT]


class EventRoles(TestCase):
    def test_saved_markers_and_decisions(self):
        r = event_roles_study.observations()
        self.assertEqual((r["raw"],r["prior"],r["supporting"],r["selected"]),(4150,3790,1990,1800))
        self.assertEqual([r[k] for k in ("present","absent","unknown")],[360]*3)

    def test_role_requires_a_matching_observation_even_when_the_action_is_solved(self):
        body = "ink()\nstamp(x)\nshow()"
        marks = ("ink()","stamp(x)","show()")
        report = analyze(body,marks)
        rows,q = select(report,ROLE)
        self.assertEqual((q["supporting"],q["answered"],q["selected"]),(2,0,1))
        self.assertEqual(fact(rows[0])["comparison"],"present")
        self.assertEqual(select(report,QUEUE)[1]["selected"],3)
        for point in marks[:2]:
            single = analyze(body,[point])
            self.assertEqual(fact(single["items"][0])["comparison"],"support")
            self.assertEqual(select(single,ROLE)[1]["selected"],1)
        self.assertEqual(select(analyze(body,marks,opts=MODEL),ROLE)[1]["selected"],3)
        n = select(analyze(body.replace("(x)","(True)"),["ink()","stamp(True)","show()"]),ROLE)[1]
        self.assertEqual((n["supporting"],n["answered"],n["selected"]),(2,1,0))

    def test_malformed_target_and_cross_policy_never_supply_evidence(self):
        initial = analyze("ink()\nstamp(x)\nshow()",["ink()","stamp(x)","show()"])
        for edit in (lambda f:f.update(policy="e"*64),lambda f:f.update(violations=[]),
                     lambda f:f.update(reached=[]),lambda f:f["events"].pop()):
            r = deepcopy(initial)
            target = next(i for i in r["items"] if fact(i)["comparison"]=="present")
            edit(fact(target))
            self.assertEqual(select(r,ROLE)[1]["selected"],3)
        for edit in (lambda i:i.update(ruleId="other"),lambda i:fact(i).update(arity=False),
                     lambda i:fact(i).update(action=9),lambda i:fact(i).update(arity=1),
                     lambda i:fact(i)["site"].update(line=17)):
            r = deepcopy(initial)
            item = next(i for i in r["items"] if fact(i).get("arity")==0)
            edit(item)
            self.assertIn(item,select(r,ROLE)[0])
        initial["sourceErrors"].append({"kind":"missing"})
        self.assertEqual(select(initial,ROLE)[1]["selected"],3)

    def test_nonreaching_and_moved_actions_cannot_borrow_proof(self):
        for body in ("show()\nink()", "if not x: ink()\nif not x: return\nshow()",
                     "other()\nink()\nshow()"):
            self.assertEqual(select(analyze(body,["show()","ink()"]),ROLE)[1]["supporting"],0)
        # The action has a proof in the head but none in the base.
        report = analyze("ink()\nshow()",["show()","ink()"],before="show()\nink()")
        self.assertEqual(select(report,ROLE)[1]["supporting"],0)
