"""Control, update and review contracts of the bounded Java assertion query."""
import unittest
from unittest.mock import patch

from jstring import Reason
from jstring.inspection import select_facts
from jstring.review_context import _fact_summary
from tests.test_finite_assertion_edges import decide
from tests.test_route_queries import observe

FACT = "finite_assertions"


class FiniteCounters(unittest.TestCase):
    def mode(self, body, **options):
        result = decide(body, **options)
        self.assertEqual(result.reason, Reason.SOLVED, result.diagnostics)
        return result.answer["facts"][FACT]["enabled"]

    def test_plain_and_compound_steps(self):
        for update in ("--i", "i--", "i -= 1", "i += -1", "i = i-1"):
            with self.subTest(update=update):
                mode = self.mode("for(int i=2; i>=0; " + update + ") { assert i>0; }")
                self.assertEqual(mode["verdictScope"], "first-visit")
                self.assertEqual(mode["verdict"], "always-pass")
                self.assertTrue(mode["anyVisitFails"])
                self.assertEqual(mode["laterFailureWitness"]["visit"], 3)

    def test_local_operand_order(self):
        f = self.mode("int a=1; a+=a; a-=a-1; assert a==1;")
        self.assertFalse(f["anyVisitFails"])

    def test_final_and_conditional_string(self):
        f = self.mode('final String tag = flag ? "ink" : null; assert ("x"+tag).length()==4;',
                      parameters="boolean flag")
        self.assertEqual(f["failureRows"], [0])

    def test_typed_concatenation(self):
        f = self.mode('String tag = null; assert (tag+1+true).length()==9 : "dots=" + false;')
        self.assertFalse(f["anyVisitFails"])
        f = self.mode('assert (1+1+"x").length()==2 && ("x"+1+1).length()==3;')
        self.assertFalse(f["anyVisitFails"])

    def test_switch_scope_ends_at_brace(self):
        f = self.mode('int n=0; switch(n){case 0: int x=2; n=x; break; default: n=1;} '
                      'int x=3; assert n+x==5;')
        self.assertFalse(f["anyVisitFails"])

    def test_string_detail_is_lazy(self):
        f = self.mode("String name=null; assert true : name.length();")
        self.assertFalse(f["anyVisitFails"])
        self.assertEqual(decide("String name=null; assert false : name.length();").reason, Reason.UNSUPPORTED)
        self.assertEqual(decide("int n=1; assert true : n++;").reason, Reason.UNSUPPORTED)

    def test_disabled_detail_is_not_read(self):
        # Enabled mode stops at the earlier assertion. Disabled mode skips both.
        f = self.mode("String name=null; assert false; assert false : name.length();")
        self.assertEqual(f["rows"]["earlierStop"], [0])

    def test_budget_and_arithmetic_limits_never_claim_no_failure(self):
        for body, reason in [
            ('int i=2147483647; i+=1; assert i>0;', Reason.UNSUPPORTED),
            ('int i=0; i+=1L; assert i==1;', Reason.UNSUPPORTED),
            ('assert true || 1L==2L;', Reason.UNSUPPORTED),
            ('String line="x"; for(int i=0;i<8;i++){line=line+line+line;} assert false;', Reason.EXHAUSTED),
        ]:
            with self.subTest(body=body):
                result = decide(body)
                self.assertEqual(result.reason, reason)
                f = result.answer["facts"][FACT]
                self.assertFalse(f["complete"])
                self.assertNotIn("anyVisitFails", f["enabled"])

    def test_unknown_detail_and_ambiguous_overload(self):
        for body, members in [
            ("assert true : shade();", ""),
            ("assert fits(1);", "private static boolean fits(int n){return true;}"
                                "private static boolean fits(long n){return false;}"),
            ("assert this.size==1;", "private int size=1;"),
            ("assert size==1;", "private static int size=1;"),
        ]:
            self.assertEqual(decide(body, members=members).reason, Reason.UNSUPPORTED)

    def test_programming_errors_propagate(self):
        with patch("jstring.finite_assertions.prepare", side_effect=ValueError("unexpected planner error")):
            with self.assertRaisesRegex(ValueError, "unexpected planner error"):
                decide("assert true;")

    def test_review_protects_the_condition_and_omits_raw_traces(self):
        self.assertNotIn(FACT, select_facts("all"))
        text = 'class Art {void draw(){ for(int i=0; i<2; i++) { assert i==0; } }}'
        result = observe({"Art.java": text}, "Art.java", "assert i==0;", FACT)
        self.assertTrue(result["needsReview"])
        self.assertIn("after-finite_assertions-conditional-domain", result["reasons"])
        for side in (result["after"], _fact_summary(result["after"])):
            mode = side["facts"][FACT]["enabled"]
            self.assertEqual(mode["verdictScope"], "first-visit")
            self.assertTrue(mode["anyVisitFails"])
            for key in ("failureRows", "visitCounts", "laterFailureWitness", "witnesses", "rows"):
                self.assertNotIn(key, mode)
