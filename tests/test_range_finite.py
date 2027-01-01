"""All-or-unknown finite domains, including unreachable exceptional expressions."""
from copy import deepcopy
from unittest import TestCase
from jstring.review import review
from jstring.review_queue import select
from jstring.shape_schema import digest
from tests.test_guarded_range import FACT, ask, WHERE
from tests.test_range_finite_languages import FINITE
from tests.test_review_contract import record


class RangeFinite(TestCase):
    def test_integer_domain_is_never_sampled(self):
        expr = "emit(x*x)"
        src = "def draw(x):\n    "+expr+"\n"
        opt = dict(FINITE,minParameter=0,maxParameter=255)
        f = ask(src,expr,opt,"p.py").answer["facts"][FACT]
        self.assertEqual((f["reached"],f["maximum"]),(256,65025))
        self.assertEqual(ask(src,expr,dict(opt,maxParameter=256),"p.py").reason.value,"exhausted")
        for invalid in (dict(opt,arithmetic=True),dict(WHERE,arithmetic="finite")):
            self.assertEqual(ask(src,expr,invalid,"p.py").reason.value,"invalid_input")

    def test_only_executed_divisions_must_be_defined(self):
        src = "def draw(x):\n    if x == 0 or 12 // x < 0:\n        return\n    emit(12 // x)\n"
        f = ask(src,"emit(12 // x)",FINITE,"p.py").answer["facts"][FACT]
        self.assertEqual((f["reached"],f["minimum"],f["maximum"]),(4,3,12))
        bad = src.replace("x == 0 or ","")
        self.assertEqual(ask(bad,"emit(12 // x)",FINITE,"p.py").reason.value,"unsupported")
        bad = src.replace("//","/")
        self.assertEqual(ask(bad,"emit(12 / x)",FINITE,"p.py").reason.value,"unsupported")

    def test_fractional_and_out_of_range_results_are_unknown(self):
        for expr in ("emit(x/3)","emit(x*2147483647)","emit(x % 0)"):
            src = "function draw(x) { "+expr+"; }"
            self.assertEqual(ask(src,expr,FINITE,"p.js").reason.value,"unsupported")
        src = "function draw(x) { emit((x*2)/2); }"
        f = ask(src,"emit((x*2)/2)",FINITE,"p.js").answer["facts"][FACT]
        self.assertEqual((f["reached"],f["below"]),(9,4))

    def test_helper_results_and_correlated_parameters(self):
        src = """class Panel {
            static int square(int t) { return t*t; }
            static void display(int a, int b) { emit(square(a) - b); }
            static void paint(int x) { display(x, x*x); }
        }"""
        opt = dict(FINITE,callers="locals",helpers="locals")
        f = ask(src,"emit(square(a) - b)",opt).answer["facts"][FACT]
        self.assertEqual((f["comparison"],f["reached"],f["minimum"],f["maximum"]),("absent",9,0,0))

    def test_finite_and_affine_agree_on_every_arriving_value(self):
        src = ("def paint(x):\n    y = 7 - 3*x\n    if x < -1 or x == 3:\n        y = x + 1\n"
               "    if x == 4:\n        return\n    emit(y)\n")
        plain = {k:v for k,v in FINITE.items() if k!="arithmetic"}
        def flatten(policy):
            f = ask(src,"emit(y)",policy,"p.py").answer["facts"][FACT]
            return {x:m*x+n for a,b,m,n in f["pieces"] for x in range(a,b+1)}
        self.assertEqual(flatten(plain),flatten(FINITE))

    def test_non_affine_replay_checks_every_input(self):
        path,expr = "p.py","emit(x % 3)"
        src = "def draw(x):\n    "+expr+"\n"
        data = review(None,{path:src.encode()},[record(path,src,expr)],whole_match=True,
                      facts=FACT,contract=FINITE)
        self.assertFalse(select(data,"guarded-range")[0])
        for change in ("domain","drop","operator"):
            page = deepcopy(data)
            f = page["items"][0]["after"]["facts"][FACT]
            if change=="domain":
                del f["policy"]["arithmetic"]
            elif change=="drop":
                f["pieces"].pop()
            else:
                f["program"][0]["arguments"][0][0] = "//"
            f["evidenceTag"] = digest({k:v for k,v in f.items() if k!="evidenceTag"})
            self.assertTrue(select(page,"guarded-range")[0],change)
