from copy import deepcopy
import json
from unittest import TestCase

from evaluation.quality import exact_words_study as study
from tests.test_argument_language import QUEUE,decision,report,select
from tests.test_word_conditions import page,result

RAW = dict(selection="sequence",question="changes",model="text",entry="paint",inputMask=1)
LOCAL = dict(RAW,letters="ab",conditions="local")


class WordIdentity(TestCase):
    def test_unbounded_text_is_not_a_character_class(self):
        for call,n in (('draw("blue")',1),("draw(x,x)",2),("draw(y,y)",1),("draw(y,x,y)",2)):
            src = "def paint(x,y): "+call+"\n"
            r = report(src,call,RAW)
            self.assertEqual(result(r)["cardinality"],[n])
            self.assertEqual(bool(select(r,QUEUE)[0]),n==2)
        r = report("def paint(x): draw(x+x)\n","x+x",dict(RAW,selection="argument"))
        self.assertEqual(result(r)["outcomes"],["variable"])
        self.assertEqual(result(r)["transformations"],0)

    def test_equality_multiplicity_and_infeasible_constraints(self):
        for test,n in (('x=="a"',1),('x=="a" or x=="b"',2),
                       ('"a" not in x and "b" not in x',1),('x!="b"',2),
                       ('x=="aaaaaaaaaaaaaaaa"',1),('x.endswith("aba")',2),
                       ('(x=="a" and y=="a") or (x=="b" and y=="b")',1)):
            r = page(test,"draw(y,x,x)",options=LOCAL)
            self.assertEqual(result(r)["cardinality"],[n],test)
            self.assertEqual(bool(select(r,QUEUE)[0]),n==2)
        r = page('x=="c"',"draw(x)",options=LOCAL)
        self.assertEqual(result(r)["comparison"],"unknown")
        self.assertTrue(select(r,QUEUE)[0])

    def test_correlated_multiple_changes_do_not_certify_individual_control(self):
        test = '(x=="a" and y=="aa") or (x=="aa" and y=="a")'
        for mask in (1,2):
            r = page(test,"draw(x,y)",options=dict(LOCAL,inputMask=mask))
            self.assertEqual(result(r)["outcomes"],["stable"])
        r = page(test,"draw(x,y)",options=dict(LOCAL,inputMask=3))
        self.assertEqual(result(r)["comparison"],"unknown")
        self.assertTrue(select(r,QUEUE)[0])
        r = page('x=="b" or y=="a"',"draw(x,y)",options=dict(LOCAL,inputMask=3))
        self.assertEqual(result(r)["outcomes"],["variable"])

    def test_composed_guard_and_same_caller(self):
        src = ('def line(a,b):\n    if a=="aba":\n        draw(a,b)\n'
               'def paint(x,y): line("a"+x,y)\n')
        r = report(src,"draw(a,b)",LOCAL)
        self.assertEqual(result(r)["outcomes"],["stable"])
        self.assertFalse(select(r,QUEUE)[0])
        src = src.replace('a=="aba"', 'a.startswith("ab")')
        r = report(src,"draw(a,b)",LOCAL)
        self.assertEqual(result(r)["outcomes"],["variable"])

    def test_fixed_inputs_at_container_materialization(self):
        src = 'def paint(x,y):\n    a = [y]\n    s = "".join(a)\n    a.append(x)\n    draw(s)\n'
        r = report(src,"draw(s)",dict(RAW,storage="accumulators"))
        self.assertEqual(result(r)["outcomes"],["stable"])
        self.assertFalse(select(r,QUEUE)[0])

    def test_missing_declared_origin_and_mutated_receipt(self):
        code = 'def paint(x,y):\n    if x=="paintSample":\n        draw(x,y)\n'
        r = report(code,"draw(x,y)",dict(RAW,conditions="local"))
        self.assertFalse(select(r,QUEUE)[0])
        self.assertNotIn("paintSample",json.dumps(r))
        for change in (lambda f:f.update(cardinality=[True]),lambda f:f.update(cardinality=[2]),
                       lambda f:f["proof"].update(symbols=[]),lambda f:f.pop("model"),
                       lambda f:f.update(model="dfa"),lambda f:f["proof"].pop("symbols")):
            other = deepcopy(r)
            change(result(other))
            self.assertTrue(select(other,QUEUE)[0])
        for key in ("entry","inputMask"):
            options = dict(RAW)
            del options[key]
            self.assertEqual(decision(code,"draw(x,y)",options).reason.value,"invalid_input")

    def test_exact_content_grading(self):
        scores = study.observations()
        hits = scores["scan"]["totals"]
        self.assertEqual((hits["candidates"],hits["reached"],hits["unlabelled"],hits["keptAll"]),
                         (585,224,361,501))
        for model in study.MODELS:
            for s in scores[model]["splits"].values():
                self.assertEqual((s["exact"],s["guards"],s["guardFailures"]),(42,14,0))
                self.assertEqual((s["tp"],s["tn"],s["fp"],s["fn"]),(21,21,0,0))
