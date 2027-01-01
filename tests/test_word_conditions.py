from copy import deepcopy
from itertools import product
import json
from unittest import TestCase

from jstring.word_conditions import _advance
from tests.test_argument_language import BASE,FACT,QUEUE,decision,report,select

PATH = dict(BASE,conditions="local",question="possible")
ANY = dict(PATH,selection="sequence",transitions=[[1,0],[1,1]])


def page(condition, call="draw(x)", extra="", options=ANY):
    src = "def paint(x,y):\n    if "+condition+":\n        "+call+"\n"+extra
    return report(src,call,options)


def result(r):
    return r["items"][0]["after"]["facts"][FACT]


class WordConditions(TestCase):
    def test_guarded_input_and_short_circuit(self):
        self.assertEqual(result(page('x == "a"'))["outcomes"],["never"])
        self.assertEqual(result(page('x.startswith("a")'))["outcomes"],["mixed"])
        self.assertEqual(result(page('x.endswith("~")'))["outcomes"],["always"])
        self.assertEqual(result(page('"~" not in x and "~" not in y',"draw(y,x)"))["outcomes"],["never"])
        self.assertEqual(result(page('x == "a" or y == "a"',"draw(y,x)"))["outcomes"],["mixed"])
        self.assertEqual(result(page('x == "a" or x == "a~"',"draw(x,x)",options=dict(PATH,selection="sequence")))["outcomes"],["never"])
        self.assertEqual(result(page('"a" == x or x != "a"'))["outcomes"],["mixed"])
        self.assertEqual(result(page('x == "a" and not uncertain()'))["comparison"],"unknown")
        self.assertEqual(result(page('x == "~"',options=dict(ANY,question="changes")))["comparison"],"absent")

    def test_caller_tuple_and_alias(self):
        extras = 'def studio(): paint("~","a")\ndef other(): paint("a","b")\n'
        r = page('x == "a"',extra=extras)
        self.assertCountEqual(result(r)["outcomes"],["unreachable","never"])
        self.assertFalse(select(r,QUEUE)[0])
        shared = 'def studio(s): paint(s,s)\n'
        self.assertEqual(result(page('x == "a"',"draw(x,y)",shared))["outcomes"],["never"])
        composed = 'def studio(s): paint(s+"~","a")\n'
        r = page('x == "a~"',extra=composed)
        self.assertEqual(result(r)["outcomes"],["always"])
        r = page('x == "a"',extra=composed)
        self.assertEqual(result(r)["comparison"],"unknown")
        self.assertTrue(select(r,QUEUE)[0])

    def test_earlier_exits_and_argument_selection(self):
        src = 'def paint(x):\n    if "~" in x:\n        return\n    if x != "a":\n        return\n    draw(x)\n'
        r = report(src,"x",PATH)
        self.assertEqual(result(r)["guardTests"],2)
        self.assertFalse(select(r,QUEUE)[0])
        src = 'def paint(x):\n    if x != "a":\n        return\n    else:\n        draw(x)\n'
        self.assertEqual(result(report(src,"x",PATH))["outcomes"],["never"])

    def test_nontext_guards_and_changed_parameter_remain(self):
        for condition in ('x == "a" and x != "a"', 'y == "a"', 'x.startswith(unknown())', 'x == y',
                          'x is None','len(x)>0','x.strip() == "a"','x == ""','x.startswith(("a","b"))'):
            r = page(condition)
            self.assertEqual(result(r)["comparison"],"unknown",condition)
            self.assertTrue(select(r,QUEUE)[0])
        for src in ('def paint(x):\n    if x=="a":\n        x = "~"\n        draw(x)\n',
                    'def paint(x):\n    while x=="a":\n        draw(x)\n',
                    'def paint(x):\n    if x=="a":\n        other(draw(x))\n'):
            r = report(src,"draw(x)",ANY)
            self.assertEqual(result(r)["comparison"],"unknown",src)
            self.assertTrue(select(r,QUEUE)[0])
        for value in ("paths",None,{},True):
            d = decision("def paint(x): draw(x)\n","x",dict(PATH,conditions=value))
            self.assertEqual(d.reason.value,"invalid_input")

    def test_no_guard_literal_and_replayed_predicates(self):
        r = page('x=="violetAtDawn"')
        self.assertFalse(select(r,QUEUE)[0])
        self.assertNotIn("violetAtDawn",json.dumps(r))
        for alter in (lambda f:f["guards"].update(gate="10"),lambda f:f.update(guardTests=False),
                      lambda f:f.update(feasible=0),lambda f:f["guards"]["tests"][0].update(size=2),
                      lambda f:f["guards"]["tests"][0].update(node=0),lambda f:f.pop("conditions"),
                      lambda f:f["proof"]["generators"][0].__setitem__(0,2)):
            copy = deepcopy(r)
            alter(result(copy))
            self.assertTrue(select(copy,QUEUE)[0])

    def test_overlap_automata_against_ordinary_text_operations(self):
        for pattern in ("a","aba","aaa","baba","abbaa"):
            for op in ("eq","starts","ends","contains"):
                states = {"":0}
                for n in range(1,8):
                    for row in product("ab#",repeat=n):
                        word = "".join(row)
                        actual = states[word] = _advance(op,pattern,states[word[:-1]],None if row[-1]=="#" else row[-1])
                        expect = {"eq":word==pattern, "starts":word.startswith(pattern),
                                  "ends":word.endswith(pattern), "contains":pattern in word}
                        self.assertEqual(actual==len(pattern),expect[op],(op,word,pattern))

    def test_limited_state_space(self):
        for guard in ('x.startswith("abcdefghijklmnopq")', " and ".join(['x=="a"']*9)):
            r = page(guard)
            self.assertEqual(result(r)["status"],"exhausted")
            self.assertTrue(select(r,QUEUE)[0])
