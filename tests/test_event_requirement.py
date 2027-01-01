from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from tests.test_review_contract import record


FILE = "Studio.py"
FACT = "event_requirement"
QUEUE = "event-requirement"
MODEL = dict(target="show",initial=0,allowed=[2],events={"ink":[1,1,1],"stamp":[[0,0,0],[0,2,2]]})


def canvas(body):
    return "def paper(x: bool, y: bool):\n    "+body.replace("\n","\n    ")+"\n"


def request(src,options=None,first=False):
    start = src.index("show()") if first else src.rindex("show()")
    return Request(FILE,start,start+6,FACT,options or MODEL)


def ask(body,options=None):
    src = canvas(body)
    return Inspector({FILE:src}).decide(request(src,options)).answer["facts"][FACT]


def report(body,options=None):
    src = canvas(body)
    return review(None,{FILE:src.encode()},[record(FILE,src,"show()")],
                  whole_match=True,facts=FACT,contract=options or MODEL)


class BackwardEvents(TestCase):
    def test_conditional_preimage_uses_both_the_call_and_argument_masks(self):
        src = "ink()\nif x: stamp(y)\nif not x: stamp(not y)\nshow()"
        fact = ask(src)
        self.assertEqual(fact["comparison"],"present")
        self.assertEqual((fact["reached"],fact["violations"]),([0,1,2,3],[1,2]))
        page = context_json(report(src),queue=QUEUE)
        self.assertIn(b'"example"',page)
        # The enclosing function is the existing PR navigation field.
        self.assertIn(b'"scope":["paper"]',page)
        for word in (b"ink",b"stamp",b"show",b"not y"):
            self.assertNotIn(word,page)

    def test_partial_reach_reassignment_dead_actions_and_no_rows(self):
        result = ask("ink()\nt=x\nif y: t=not t\nif not t: return\nstamp(t)\nshow()")
        self.assertEqual((result["comparison"],result["reached"],result["excluded"]),("absent",[1,2],[0,3]))
        self.assertEqual(ask("if x:\n    other()\n    return\nink()\nstamp(True)\nshow()")["comparison"],"absent")
        f = ask("if x: return\nif not x: return\nshow()")
        self.assertEqual((f["comparison"],f["reached"]),("absent",[]))

    def test_selected_site_and_contract_are_not_cached_as_program_state(self):
        from jstring.event_requirement import _compile
        src = canvas("ink()\nshow()\nstamp(True)\nshow()\nink()")
        v = Inspector({FILE:src})
        negative = request(src)
        positive = request(src,first=True)
        other = request(src,dict(MODEL,allowed=[1]))
        with patch("jstring.event_requirement._compile",wraps=_compile) as compiler:
            facts = [a.answer["facts"][FACT] for a in v.decide_many([negative,positive,other])]
            self.assertEqual([f["comparison"] for f in facts],["absent","present","present"])
            self.assertEqual(compiler.call_count,1)
        facts[0]["transitions"][0][0].clear()
        self.assertEqual(v.decide(negative).answer["facts"][FACT]["comparison"],"absent")

    def test_invalid_contract_unknown_effect_and_budget(self):
        for override in [dict(events={}),dict(initial=True),dict(allowed=[2,2]),dict(allowed=[]),
                         dict(events={"mark":[1,0],"stroke":[1]}),dict(target="ink"),
                         dict(events={"mark":[[0,1]]}),dict(events={"x.y":[0]}),
                         dict(events={"mark":[True,0]}),dict(events={"mark":[0,9]})]:
            src = canvas("show()")
            d = Inspector({FILE:src}).decide(request(src,dict(MODEL,**override)))
            self.assertEqual(d.reason.value,"invalid_input",override)
        for setup in ("other()","stamp(more())","ink(x)","stamp()","ink=x\nink()",
                      "while x: ink()","x=False","if False: x=not x","t=2","brush.ink()"):
            f = ask(setup+"\nshow()")
            self.assertEqual((f["complete"],f["events"]),(False,[]),setup)
        self.assertEqual(ask("ink()\n"*64+"show()")["status"],"exhausted")

    def test_negative_requires_an_independent_forward_replay(self):
        r = report("ink()\nstamp(True)\nshow()")
        self.assertEqual(select(r,QUEUE)[1]["deferred"],1)
        for edit in (lambda f:f.update(initial=True),lambda f:f.update(reached=[]),
                     lambda f:f["events"].pop(),lambda f:f["events"].reverse(),
                     lambda f:f["events"][1].update(on=[],off=list(range(4))),
                     lambda f:f["events"][1].update(off=[0]),
                     lambda f:f["events"][0].update(action=8),lambda f:f.update(violations=[1]),
                     lambda f:f.update(transitions=[[]]),lambda f:f.update(policy=""),
                     lambda f:f["events"][0]["site"].update(line=False)):
            fresh = deepcopy(r)
            edit(fresh["items"][0]["after"]["facts"][FACT])
            self.assertEqual(select(fresh,QUEUE)[1]["selected"],1)
        self.assertEqual(select(report("ink()\nshow()"),QUEUE)[1]["selected"],1)
        self.assertEqual(select(report("other()\nshow()"),QUEUE)[1]["selected"],1)
