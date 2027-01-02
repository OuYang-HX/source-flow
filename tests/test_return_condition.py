"""The correct cut on a returned code may be unrelated to the input cut."""
from copy import deepcopy
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review_queue import select
from jstring.shape_schema import digest
from tests.test_condition_state import ask, FACT
from tests.test_integer_change import paired
from tests.test_integer_context import change


OPT = dict(property="differs",basis="return",operator="<",threshold=0,helpers="locals",
           minParameter=-5,maxParameter=5)
TEST = "if (shade < 0) { emit(x); }"


def drawing(stmt=TEST,helper="return 1-x;",prefix="int shade = tone(x);"):
    return ("class Panel { static int tone(int x){"+helper+"} "
            "static void draw(int x){"+prefix+stmt+"} }")


class ReturnCondition(TestCase):
    def test_compare_with_the_result_instead_of_the_original_parameter(self):
        f = ask(drawing(),TEST,OPT).answer["facts"][FACT]
        self.assertEqual(f["comparison"],"absent",f.get("reasons"))
        self.assertEqual((f["reached"],f["trueCount"],f["mismatches"]),(11,4,0))
        stmt = TEST.replace("shade","x")
        g = ask(drawing(stmt),stmt,OPT).answer["facts"][FACT]
        self.assertEqual(g["mismatches"],9)
        self.assertEqual(g["firstMismatch"],dict(input=-5,returned=6,actual="true",expected="false"))

    def test_inline_branching_helper_and_short_circuit(self):
        stmt = "if (tone(x) <= 0 && x != 1) { emit(x); }"
        src = drawing(stmt,"if(x<0){return -1;} return x;","")
        f = ask(src,stmt,OPT).answer["facts"][FACT]
        self.assertEqual(f["returnContext"],"inline")
        self.assertEqual((f["mismatches"],f["firstMismatch"]["input"]),(1,0))
        for test in ("x>0 && tone(x)<0","tone(x)<tone(x+1)"):
            stmt = "if ("+test+") { emit(x); }"
            self.assertEqual(ask(drawing(stmt,prefix=""),stmt,OPT).reason.value,"unsupported")

    def test_snapshot_path_with_constant_entry(self):
        path = "art/view.py"
        stmt = "if value <= 0:\n        emit(value)"
        files = {path:"from tone import hue\ndef view(x):\n    value = hue(x)\n    "+stmt+"\n",
                 "art/tone.py":"def hue(z):\n    return z-2\n",
                 "art/main.py":"from view import view\ndef paint():\n    view(2)\n"}
        start = files[path].index(stmt)
        req = Request(path,start,start+len(stmt),FACT,dict(OPT,helpers="snapshot",callers="snapshot"))
        f = Inspector(files).decide(req).answer["facts"][FACT]
        self.assertEqual(f["comparison"],"present",f.get("reasons"))
        self.assertEqual(f["firstMismatch"],dict(input=None,route=0,returned=0,actual="true",expected="false"))
        self.assertEqual(f["inputCountByRoute"],[1])

    def test_nontrivial_prefix_wide_intervals_and_unsupported_provenance(self):
        src = drawing(prefix="if(x<0)return; int shade = tone(x);")
        options = dict(OPT,minParameter=-1000000000,maxParameter=1000000000)
        f = ask(src,TEST,options).answer["facts"][FACT]
        self.assertEqual((f["reached"],f["trueCount"],f["mismatches"]),(1000000001,999999999,0))
        for prefix in ("int shade = x;", "int shade = tone(x)+1;", "int shade = tone(x); shade = x;"):
            self.assertEqual(ask(drawing(prefix=prefix),TEST,OPT).reason.value,"unsupported")
        for options in (dict(OPT,basis="other"),dict(OPT,property="always-true"),
                        {k:v for k,v in OPT.items() if k!="helpers"}):
            self.assertEqual(ask(drawing(),TEST,options).reason.value,"invalid_input")

    def test_helper_only_edit_changes_expected_predicate(self):
        test = TEST.replace("shade","x")
        before,after = drawing(test,"return x;"),drawing(test,"return x-1;")
        page = paired(before,after,test,FACT,OPT)
        delta = change(page,"condition-change")
        self.assertEqual((delta["observation"],delta["different"]),("return-check",1))
        self.assertEqual(delta["first"]["after"],dict(actual="false",expected="true"))
        good = paired(before,before,test,FACT,OPT)
        self.assertFalse(select(good,"condition-state")[0])
        self.assertFalse(select(good,"condition-change")[0])
        for field,value in (("returnContext","inline"),("checkPieces",[]),("returnSite",{}),("mismatches",2)):
            bad = deepcopy(good)
            f = bad["items"][0]["after"]["facts"][FACT]
            f[field] = value
            f["evidenceTag"] = digest({k:v for k,v in f.items() if k!="evidenceTag"})
            self.assertTrue(select(bad,"condition-change")[0],field)
