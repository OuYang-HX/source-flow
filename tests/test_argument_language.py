from copy import deepcopy
from itertools import product
import json
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from tests.test_review_contract import record

PATH,FACT,QUEUE = "page.py","argument_language","argument-language"
BASE = dict(selection="argument",model="dfa",question="changes",alphabet="~",initial=0,
            accepting="01",transitions=[[1,0],[0,1]])


def decision(text,selected,options=BASE,path=PATH):
    a = text.encode().rindex(selected.encode())
    return Inspector({path:text}).decide(Request(path,a,a+len(selected.encode()),FACT,options))


def fact(expression, *, prefix="", suffix="", options=BASE):
    src = prefix+"def paint(x,y):\n    draw("+expression+")\n"+suffix
    return decision(src,expression,options).answer["facts"][FACT]


def report(src,selected,options=BASE,path=PATH):
    return review(None,{path:src.encode()},[record(path,src,selected)],facts=FACT,
                  whole_match=True,contract=options)


class OpenWords(TestCase):
    def test_repeated_reads_and_independent_slots(self):
        mixed = fact("x+y")
        self.assertEqual((mixed["outcomes"],mixed["transformations"]),(["mixed"],0))
        same = fact("x+x")
        self.assertEqual((same["outcomes"],same["transformations"],same["repeated"]),(["never"],2,[1]))
        twice = "def twice(z: str) -> str:\n    left = z\n    return left+z\n"
        f = fact('twice(x)+"~"',prefix=twice)
        self.assertEqual((f["outcomes"],f["comparison"]),(["always"],"absent"))
        g = fact('twice(x)+"~"',prefix=twice,options=dict(BASE,question="possible"))
        self.assertEqual(g["comparison"],"present")
        self.assertEqual(fact("x",options=dict(BASE,letters="ab"))["outcomes"],["never"])

    def test_callers_are_distinct_from_open_inputs(self):
        f = fact("x+y",suffix='def first(): paint("a","~")\ndef second(): paint("a","a")\n')
        self.assertEqual(sorted(f["outcomes"]),["always","never"])
        self.assertEqual((f["openParameters"],f["comparison"]),(0,"absent"))
        alias = fact("x+y",suffix="def other(v): paint(v,v)\n")
        self.assertEqual((alias["outcomes"],alias["openParameters"]),(["never"],1))
        self.assertEqual(fact("x+y",suffix="def other(v,w): paint(v,w)\n")["outcomes"],["mixed"])

    def test_annotation_conflicts_and_unsupported_values_stay(self):
        snippets = ((PATH,"def paint(x: int):\n    draw(x+x)\n"),
                    ("A.java","class A { static void paint(int x){ draw(x+x); } }"),
                    ("f.go","package art\nfunc paint(x int){ draw(x+x) }"),
                    ("f.ts","function paint(x: number) { draw(x+x); }"),
                    (PATH,"def paint(y):\n    x: int = y\n    draw(x+x)\n"),
                    (PATH,"def paint(x): draw(x+x)\ndef earlier(y: int): paint(y)\n"))
        for file,code in snippets:
            page = report(code,"x+x",dict(BASE,question="possible"),file)
            self.assertEqual(page["items"][0]["after"]["facts"][FACT]["comparison"],"unknown",code)
            self.assertTrue(select(page,QUEUE)[0])
        for operand in ("3", "x*2", "unknown(x)", "x if y else x", 'x+"a\\nb"'):
            self.assertEqual(fact(operand)["comparison"],"unknown")

    def test_replay_and_redaction(self):
        src = 'def drawPanel(x):\n    draw(x,"orchid",x)\n'
        call = 'draw(x,"orchid",x)'
        options = dict(BASE,selection="sequence")
        r = report(src,call,options)
        self.assertFalse(select(r,QUEUE)[0])
        self.assertNotIn("orchid",json.dumps(r))
        self.assertNotIn(b"orchid",context_json(r,queue=QUEUE))
        for mutate in (lambda f:f.update(callerCases=True),lambda f:f["roots"].reverse(),
                       lambda f:f.update(outcomes=["mixed"]),lambda f:f.update(repeated=[False]),
                       lambda f:f["proof"].update(initial=True),
                       lambda f:f["proof"]["generators"][0].__setitem__(0,False),
                       lambda f:f["proof"].update(literals=[]),
                       lambda f:f["nodes"][0]["edges"][0].update(to=0)):
            copy = deepcopy(r)
            mutate(copy["items"][0]["after"]["facts"][FACT])
            self.assertTrue(select(copy,QUEUE)[0])
        src = "def paint(x):\n    draw(x+x)\n"
        self.assertFalse(select(report(src,"x+x"),QUEUE)[0])

    def test_all_two_state_binary_alphabets_against_independent_bounded_words(self):
        # At most four distinct functions on two states. A shortest
        # representative therefore has length at most three.
        words = ["".join(seq) for length in range(4) for seq in product("ab",repeat=length)]
        for a,b,c,d in product(range(2),repeat=4):
            table = [[a,b,0],[c,d,0]]
            def scan(word):
                state = 0
                for ch in word:
                    state = table[state][int(ch=="b")]
                return state
            opts = dict(BASE,letters="ab",alphabet="ab",transitions=table)
            for expr,assemble in (('x+"a"+x',lambda x,y:x+"a"+x),
                                  ("y+x+y",lambda x,y:y+x+y),
                                  ("x+y+x+y",lambda x,y:x+y+x+y)):
                results = {scan(assemble(x,y)) for x in words for y in words}
                expected = "mixed" if len(results)==2 else "always" if 1 in results else "never"
                self.assertEqual(fact(expr,options=opts)["outcomes"],[expected])

    def test_limits_are_demand_driven_and_contract_is_strict(self):
        # A cycle and a swap generate every permutation of six states.
        table = [[(i+1)%6,1-i if i<2 else i,i] for i in range(6)]
        opts = dict(BASE,alphabet="ab",transitions=table,accepting="000001")
        self.assertEqual(fact("x",options=opts)["outcomes"],["mixed"])
        f = fact("x+x",options=opts)
        self.assertEqual((f["status"],f["nodes"],f["outcomes"]),("exhausted",[],[]))
        for diff in (dict(letters=""),dict(letters="xx"),dict(selection="all"),
                     dict(question="either"),dict(initial=False),dict(transitions=[[1]])):
            d = decision("def paint(x): draw(x+x)\n","x+x",dict(BASE,**diff))
            self.assertEqual(d.reason.value,"invalid_input")
