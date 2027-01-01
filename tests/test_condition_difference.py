"""Contracts compare the initial input with a threshold at the observation."""
from copy import deepcopy
import operator
from unittest import TestCase

from jstring.review_queue import select
from jstring.shape_schema import digest
from tests.test_condition_state import FACT, FALSE, ask, paint
from tests.test_integer_change import paired
from tests.test_integer_context import change


SPEC = dict(FALSE,property="differs",operator="<",threshold=5)


class ConditionDifference(TestCase):
    def test_reference_operators_match_finite_enumeration(self):
        stmt = "if (x != 2 && x <= 6) { emit(x); }"
        for op,test in (("<",operator.lt),("<=",operator.le),(">",operator.gt),
                        (">=",operator.ge),("==",operator.eq),("!=",operator.ne)):
            for boundary in (-12,-10,0,2,6,10,15):
                expected = [x for x in range(-10,11) if test(x,boundary)!=(x!=2 and x<=6)]
                f = ask(paint("",stmt),stmt,dict(SPEC,operator=op,threshold=boundary)).answer["facts"][FACT]
                self.assertEqual(f["mismatches"],len(expected))
                self.assertEqual(f["firstMismatch"]["input"],expected[0])

    def test_full_width_threshold_and_filtered_local(self):
        stmt = "if (x <= 4) { emit(x); }"
        options = dict(SPEC,minParameter=-(1<<31),maxParameter=(1<<31)-1)
        f = ask(paint("",stmt),stmt,options).answer["facts"][FACT]
        self.assertEqual((f["reached"],f["mismatches"],f["firstMismatch"]),(1<<32,0,None))
        src = paint("if(x == 4) return; x = x+2;",stmt)
        f = ask(src,stmt,SPEC).answer["facts"][FACT]
        self.assertEqual((f["reached"],f["mismatches"]),(20,1))
        self.assertEqual(f["firstMismatch"],dict(input=3,expected="true",actual="false"))

    def test_local_call_routes_retain_the_original_input(self):
        stmt = "if (t < 5) { emit(t); }"
        src = ("class Panel { static void view(int t){"+stmt+"}"
               "static void direct(int x){view(x);} static void shifted(int x){view(x+1);} }")
        f = ask(src,stmt,dict(SPEC,callers="locals")).answer["facts"][FACT]
        self.assertEqual((f["reached"],f["mismatches"]),(42,1))
        self.assertEqual(f["firstMismatch"],dict(route=1,input=4,expected="true",actual="false"))

    def test_sql_unknown_is_distinct_even_when_both_would_drop_a_row(self):
        stmt = "WHERE x IN (2, NULL)"
        src = "SELECT x FROM palette "+stmt
        f = ask(src,stmt,dict(SPEC,column="x",operator="==",threshold=2),"p.sql").answer["facts"][FACT]
        self.assertEqual((f["unknownCount"],f["mismatches"]),(20,20))
        self.assertEqual(f["firstMismatch"],dict(input=-10,expected="false",actual="unknown"))

    def test_contract_shape_and_no_vacuous_match(self):
        stmt = "if (x < 5) { emit(x); }"
        for spec in (dict(FALSE,property="differs"),dict(SPEC,operator="="),
                     dict(SPEC,threshold=True),dict(SPEC,threshold=1<<31),dict(FALSE,threshold=5)):
            self.assertEqual(ask(paint("",stmt),stmt,spec).reason.value,"invalid_input")
        self.assertEqual(ask(paint("if (x < 50) return;",stmt),stmt,SPEC).reason.value,"unsupported")

    def test_pr_replay_and_context_even_if_the_site_did_not_move(self):
        stmt = "if (t < 5) { emit(t); }"
        old = paint("int t=x;",stmt)
        new = paint("int t=x+1;",stmt)
        report = paired(old,new,stmt,FACT,SPEC)
        self.assertEqual(select(report,"condition-state")[1]["retainedByReason"],{"mismatch":1})
        diff = change(report,"condition-change")
        self.assertEqual(diff["first"],dict(input=4,change="value",before="true",after="false"))
        good = paired(old,old,stmt,FACT,SPEC)
        self.assertFalse(select(good,"condition-state")[0])
        for key,value in (("firstMismatch",{}),("mismatches",1)):
            bad = deepcopy(good)
            f = bad["items"][0]["after"]["facts"][FACT]
            f[key] = value
            f["evidenceTag"] = digest({k:v for k,v in f.items() if k!="evidenceTag"})
            self.assertTrue(select(bad,"condition-state")[0])
