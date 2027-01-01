"""Pointwise arithmetic consistency, including the single intersection case."""
from copy import deepcopy
from unittest import TestCase
from jstring.review import review
from jstring.review_queue import select
from jstring.shape_schema import digest
from tests.test_guarded_range import FACT, ask
from tests.test_review_contract import record

FORM = dict(selection="formula",minParameter=-5,maxParameter=5,scale=2,offset=1)


class RangeFormula(TestCase):
    def test_only_one_common_value(self):
        src = "def scale(x):\n    return 1 - x\n"
        f = ask(src,"return 1 - x",FORM,"paint.py").answer["facts"][FACT]
        self.assertEqual(f["comparison"],"present",f.get("reasons"))
        self.assertEqual((f["below"],f["above"],f["mismatches"]),(5,5,10))
        self.assertEqual(f["firstMismatch"],dict(input=-5,expected=-9,actual=6))

    def test_first_point_agrees_then_guard_restricts_remainder(self):
        src = "def scale(x):\n    if x < 0:\n        return 0\n    return x + 1\n"
        f = ask(src,"x + 1",FORM,"p.py").answer["facts"][FACT]
        self.assertEqual((f["reached"],f["mismatches"]),(6,5))
        self.assertEqual(f["firstMismatch"],dict(input=1,expected=3,actual=2))

    def test_route_composition_preserves_the_entry_parameter(self):
        src = """class Panel {
            static int plus(int a) { return a + 1; }
            static void show(int tone) { emit(plus(tone)); }
            static void draw(int x) { show(2 * x); }
        }"""
        opt = dict(FORM,callers="locals",helpers="locals")
        f = ask(src,"plus(tone)",opt).answer["facts"][FACT]
        self.assertEqual(f["comparison"],"absent",f.get("reasons"))
        self.assertEqual((f["mismatches"],f["firstMismatch"]),(0,None))

    def test_sql_plain_formula_and_bad_bindings(self):
        opt = dict(FORM,column="x")
        expr = "s.x + s.x + 1"
        src = "SELECT "+expr+" FROM palette AS s;"
        f = ask(src,expr,opt,"p.sql").answer["facts"][FACT]
        self.assertEqual(f["comparison"],"absent",f.get("reasons"))
        self.assertEqual(len(f["references"]),2)
        for text in ("x+y","other.x + 1","f(x)","x / 3","x*x"):
            data = "SELECT "+text+" FROM palette;"
            self.assertEqual(ask(data,text,opt,"p.sql").answer["facts"][FACT]["comparison"],"unknown")

    def test_expected_values_must_fit_the_declared_domain(self):
        for opt in (dict(FORM,scale=0.0),dict(FORM,offset=True),dict(FORM,scale=2147483647),
                    dict(FORM,minAllowed=0),dict(FORM,column="x",helpers="locals")):
            res = ask("def paint(x):\n    return x\n","return x",opt,"a.py")
            self.assertEqual(res.reason.value,"invalid_input")

    def test_queue_replays_expected_and_actual(self):
        for path,src,term,policy in (
                ("p.py","def paint(x):\n    return x + x + 1\n","return x + x + 1",FORM),
                ("p.sql","SELECT x + x + 1 FROM paint;","x + x + 1",dict(FORM,column="x"))):
            with self.subTest(path=path):
                data = review(None,{path:src.encode()},[record(path,src,term)],whole_match=True,
                              facts=FACT,contract=policy)
                self.assertFalse(select(data,"guarded-range")[0])
                for case in ("shift","count","position","weight"):
                    changed = deepcopy(data)
                    f = changed["items"][0]["after"]["facts"][FACT]
                    if case=="shift":
                        f["policy"]["offset"] = 0
                    elif case=="count":
                        f["mismatches"] = True
                    elif case=="weight":
                        f["pieces"][0][-2] = 3
                    elif path.endswith(".sql"):
                        f["references"].reverse()
                    else:
                        f["expressionSite"]["byteOffset"]["start"] += 1
                    f["evidenceTag"] = digest({k:v for k,v in f.items() if k!="evidenceTag"})
                    self.assertTrue(select(changed,"guarded-range")[0])
