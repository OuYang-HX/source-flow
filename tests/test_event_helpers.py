from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector
from jstring.review import review
from jstring.review_queue import select
from tests.test_event_requirement import FILE, FACT, MODEL, QUEUE, canvas, record, request

POLICY = dict(MODEL, helpers="direct")
PAIR = """def write(v: bool):
    stamp(v)
def brush(a: bool, b: bool):
    if a: return
    write(b)
"""


def report(body, helpers=PAIR, *, points=("show()",), contract=POLICY):
    src = helpers+canvas(body)
    return review(None,{FILE:src.encode()},[record(FILE,src,c) for c in points],whole_match=True,
                  facts=FACT,contract=contract)


def fact(r):
    return r["items"][-1]["after"]["facts"][FACT]


class HelperEvents(TestCase):
    def test_composed_rows_fresh_invocations_and_early_returns(self):
        body = "ink()\nbrush(x,y)\nbrush(not x,not y)\nshow()"
        f = fact(report(body))
        self.assertEqual(f["violations"],[0,3])
        self.assertEqual([g["parent"] for g in f["frames"]],[-1,0,-1,2])
        self.assertEqual([g["rows"] for g in f["frames"]],
                         [[0,1,2,3],[0,1,-1,-1],[3,2,1,0],[0,1,-1,-1]])
        self.assertEqual([e["on"] for e in f["events"]],[[],[1],[2]])
        self.assertEqual(f["events"][1]["site"],f["events"][2]["site"])
        self.assertTrue(select(report(body),QUEUE)[0])
        self.assertEqual(fact(report(body,contract=MODEL))["comparison"],"unknown")

    def test_callee_definition_after_caller_and_reuse_across_policies(self):
        from jstring.event_requirement import _compile
        src = canvas("ink()\nbrush(x,True)\nbrush(not x,True)\nshow()")+PAIR
        view = Inspector({FILE:src})
        a,b = request(src,POLICY),request(src,dict(POLICY,allowed=[0]))
        with patch("jstring.event_requirement._compile",wraps=_compile) as compiler:
            decisions = view.decide_many([a,b,a])
            self.assertEqual([d.answer["facts"][FACT]["comparison"] for d in decisions],
                             ["absent","present","absent"])
            self.assertEqual(compiler.call_count,3)
        page = review(None,{FILE:src.encode()},[record(FILE,src,"show()")],whole_match=True,
                      facts=FACT,contract=POLICY)
        self.assertFalse(select(page,QUEUE)[0])

    def test_only_actual_input_rows_are_explored(self):
        helper = """def act(z: bool):
    if z: hidden()
    ink()
"""
        r = report("if x: return\nact(x)\nstamp(True)\nshow()",helper)
        self.assertEqual((fact(r)["reached"],fact(r)["comparison"]),([0,1],"absent"))
        self.assertFalse(select(r,QUEUE)[0])
        self.assertEqual(fact(report("act(x)\nshow()",helper))["comparison"],"unknown")

    def test_missing_call_or_damaged_row_provenance_prevents_exclusion(self):
        r = report("ink()\nbrush(x,True)\nbrush(not x,True)\nshow()")
        self.assertFalse(select(r,QUEUE)[0])
        for change in (lambda f:f["frames"][0]["rows"].__setitem__(0,False),
                       lambda f:f["frames"][1].update(parent=2),
                       lambda f:f["frames"][1]["rows"].__setitem__(1,0),
                       lambda f:f["frames"][1].update(declaration=f["entry"]),
                       lambda f:f["frames"][1].update(site=f["frames"][0]["site"]),
                       lambda f:f["events"][1].update(frame=True),
                       lambda f:f["events"][1].update(localOn=[]),
                       lambda f:f["events"][1].update(frame=3),
                       lambda f:f.update(callCount=2),lambda f:f["events"].reverse(),
                       lambda f:f.pop("entry")):
            copy = deepcopy(r)
            change(fact(copy))
            self.assertTrue(select(copy,QUEUE)[0])

    def test_ambiguous_indirect_and_unbounded_calls_fail_closed(self):
        for helper,call in ((PAIR+PAIR,"brush(x,y)"), (PAIR,"brush(x)"),(PAIR,"write(x,y)"),
                            (PAIR,"write(v=x)"),(PAIR,"m.write(y)"),(PAIR,"stamp(x,y)"),
                            (PAIR,"write = x\nwrite(x)"),("def ink(): pass\n","ink()"),
                            ("def a(): b()\ndef b(): a()\n","a()"),
                            ("def a(ñ: bool): ink()\n","a(True)")):
            f = fact(report(call+"\nshow()",helper))
            self.assertEqual(f["comparison"],"unknown",call)
            self.assertFalse(f["complete"])
        chain = "".join(f"def f{i}(): f{i+1}()\n" for i in range(4))+"def f4(): ink()\n"
        for helpers,steps in ((chain,"f0()"),("def tap(): ink()\n","tap()\n"*33)):
            f = fact(report(steps+"\nshow()",helpers))
            self.assertEqual((f["status"],f["events"]),("exhausted",[]))
        src = canvas("show()")
        for mode in ("all",False,{}):
            d = Inspector({FILE:src}).decide(request(src,dict(MODEL,helpers=mode)))
            self.assertEqual(d.reason.value,"invalid_input")

    def test_action_roles_still_require_same_review_evidence(self):
        opts = dict(POLICY,classify="markers")
        body = "ink()\nbrush(False,True)\nshow()"
        r = report(body,points=("stamp(v)","ink()","show()"),contract=opts)
        kept,summary = select(r,"event-observations")
        self.assertEqual((kept,summary["supporting"]),([],2))
        alone = report(body,points=("stamp(v)",),contract=opts)
        self.assertTrue(select(alone,"event-observations")[0])
