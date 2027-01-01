from copy import deepcopy
from itertools import product
from unittest import TestCase

from evaluation.quality import word_slots_study as study
from tests.test_argument_language import BASE,FACT,PATH,QUEUE,Inspector,Request,decision,report,select
from tests.test_word_conditions import page,result


OPTIONS = dict(BASE,selection="sequence",entry="paint",inputMask=1)


class NamedWordInfluence(TestCase):
    def test_fixed_parameter_and_stop_at_entry(self):
        src = 'def paint(x,y): draw(x,x,y)\ndef studio(): paint("~","a")\n'
        for mask,expected in ((1,False),(2,True),(3,True)):
            r = report(src,"draw(x,x,y)",dict(OPTIONS,inputMask=mask))
            f = result(r)
            self.assertEqual((f["usedMask"],f["influence"],f["outcomes"]),(3,[expected],["mixed"]))
            self.assertEqual(bool(select(r,QUEUE)[0]),expected)
        for arg,mask in (("y",2),('"a"',0)):
            call = "draw("+arg+")"
            r = report("def paint(x,y): "+call+"\n",call,OPTIONS)
            self.assertEqual(result(r)["usedMask"],mask)
            self.assertFalse(select(r,QUEUE)[0])

    def test_cross_file_snapshot_update_and_parameter_swap(self):
        base = "def line(a,b): draw(a,b,b)\n"
        other = "from page import line as nextRow\ndef paint(x,y): nextRow(y,x)\n"
        ins = Inspector({PATH:base,"scene.py":other})
        request = Request(PATH,base.index("draw"),len(base)-1,FACT,dict(OPTIONS,entryFile="scene.py"))
        def answer(inspector):
            return inspector.decide(request).answer["facts"][FACT]
        self.assertEqual(answer(ins)["influence"],[False])
        changed = ins.updated({PATH:base,"scene.py":other.replace("nextRow(y,x)","nextRow(x,y)")})
        self.assertEqual(answer(changed)["influence"],[True])
        self.assertEqual(answer(ins)["influence"],[False])

    def test_invocations_and_unrelated_inputs(self):
        src = "def inner(a,b): draw(a,b,b)\ndef paint(x,y):\n    inner(x,y)\n    inner(y,x)\n"
        r = report(src,"draw(a,b,b)",OPTIONS)
        self.assertCountEqual(result(r)["influence"],[True,False])
        self.assertTrue(select(r,QUEUE)[0])
        for code in (src+"def other(u): inner(u,u)\n",src+"def paint(x,y): pass\n"):
            r = report(code,"draw(a,b,b)",OPTIONS)
            self.assertEqual(result(r)["comparison"],"unknown")
            self.assertTrue(select(r,QUEUE)[0])

    def test_guard_truth_is_part_of_the_fixed_class(self):
        # a and b have identical output effects but different local test results.
        guard = '(y=="a" and x=="a") or (y=="b" and x=="~")'
        for mask,varies in ((1,False),(2,False),(3,True)):
            r = page(guard,"draw(x,y)",options=dict(OPTIONS,inputMask=mask,conditions="local"))
            self.assertEqual(result(r)["outcomes"],["mixed"])
            self.assertEqual(result(r)["influence"],[varies])
            self.assertEqual(bool(select(r,QUEUE)[0]),varies)
        condition = '(x=="~" or x=="a") and y=="b"'
        r = page(condition,"draw(x,y)",options=dict(OPTIONS,conditions="local"))
        self.assertEqual(result(r)["influence"],[True])

    def test_origin_and_fixed_group_evidence(self):
        src = 'def paint(x,y):\n    pad=[x,x,y]\n    draw("".join(pad))\n'
        r = report(src,'draw("".join(pad))',dict(OPTIONS,storage="accumulators"))
        self.assertFalse(select(r,QUEUE)[0])
        for alter in (lambda f:f.pop("inputMask"),lambda f:f.update(usedMask=2),
                      lambda f:f.update(inputMask=True),lambda f:f["parameters"].reverse(),
                      lambda f:f.update(fixedCases=[0]),lambda f:f.update(influence=[0]),
                      lambda f:f.update(inputMask=2),lambda f:f["entry"].update(file="unrelated.py")):
            copy = deepcopy(r)
            alter(result(copy))
            self.assertTrue(select(copy,QUEUE)[0])

    def test_all_binary_two_state_tables(self):
        # Any two-state transformation over two symbols has a representative of length <= 3.
        words = ["".join(w) for n in range(4) for w in product("~a",repeat=n)]
        for a,b,c,d in product(range(2),repeat=4):
            table = [[a,b],[c,d]]
            def accepts(word):
                q = 0
                for letter in word:
                    q = table[q][int(letter!="~")]
                return q
            for call,compose in (("draw(x,y,x)",lambda x,y:x+y+x),("draw(y,x,y)",lambda x,y:y+x+y)):
                expect = any(len({accepts(compose(x,y)) for x in words})==2 for y in words)
                r = report("def paint(x,y): "+call+"\n",call,dict(OPTIONS,transitions=table))
                self.assertEqual(result(r)["influence"],[expect])
                self.assertEqual(bool(select(r,QUEUE)[0]),expect)

    def test_input_contract(self):
        for changes in (dict(entry="paint"),dict(inputMask=1),dict(entryFile="abc.py"),
                        dict(entry="paint",inputMask=0),dict(entry="paint",inputMask=1,question="possible")):
            d = decision("def paint(x): draw(x)\n","x",dict(BASE,**changes))
            self.assertEqual(d.reason.value,"invalid_input")

    def test_hand_labels_and_position_grading(self):
        scores = study.observations()
        hits = scores["scan"]["totals"]
        self.assertEqual((hits["candidates"],hits["reached"],hits["unlabelled"],hits["keptAll"]),
                         (1050,320,730,930))
        for model in study.MODELS:
            for s in scores[model]["splits"].values():
                self.assertEqual((s["exact"],s["guards"],s["guardFailures"]),(60,20,0))
                self.assertEqual((s["tp"],s["tn"],s["fp"],s["fn"]),(30,30,0,0))
