"""Normal Java return operands in inferred integer evidence."""
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector
from jstring.inferred_constraints import InferredFlow
from tests.test_contracts import selected

_FACT = "inferred_constraints"
_DOTS = "static int light(){return 7;} static int dark(){return 4;}"


def _query(head, expr):
    text = "// 画板\nclass Print { " + head + " static int draw(){return §" + expr + "§;} }"
    return selected("Print.java",text)


def _sites(view, span, role="return"):
    answer = view.at(*span, facts=_FACT)["facts"][_FACT]
    sites = []
    for p in answer["evidence"]:
        if p["role"] == role:
            data = view.evaluator._data[p["file"]]
            site = p["byteOffset"]
            sites.append((p["file"],data[site["start"]:site["end"]].decode()))
    return answer, sites


class ReturnEvidence(TestCase):
    def check(self, source, call, value, expected):
        view, span = _query(_DOTS+source,call)
        first, sites = _sites(view,span)
        self.assertTrue(first["complete"])
        self.assertEqual(first["values"], [value])
        self.assertCountEqual([text for _,text in sites],expected)
        first["evidence"].clear()
        self.assertEqual(_sites(view,span)[1],sites)

    def test_unselected_branch_and_parentheses(self):
        body = "static int hue(int n){if(n<1)return ((light())); return (dark());}"
        self.check(body,"hue(0)",7,["((light()))","7"])
        self.check(body,"hue(1)",4,["(dark())","4"])
        self.check("static int hue(boolean n){return n ? light() : dark();}",
                   "hue(false)",4,["n ? light() : dark()","4"])

    def test_evaluated_and_unused_are_not_value_evidence(self):
        self.check("static int hue(int a,int b){return a;}",
                   "hue(dark(),light())",4,["a","4"])
        self.check("static int hue(int a){int old=light(); return a+dark();}",
                   "hue(2)",6,["a+dark()","4"])

    def test_single_return_summary_matches_lowering_with_original_offsets(self):
        from tests.test_inferred_constraints import inspect
        for token in ("byte","short","char","int","long","boolean"):
            operands = ("true","flag","((flag))") if token=="boolean" else (
                "1","'C'","flag","((flag))","((5 /* paper */))","(1+2)")
            for operand in operands:
                for actual in ("input", "true" if token=="boolean" else f"({token})5"):
                    result = "light("+actual+")"
                    if token=="boolean":
                        result += " ? 3 : 9"
                    source = (f"static {token} light({token} flag){{return {operand};}}"
                              f"long f({token} input){{return §{result}§;}}")
                    with self.subTest(source=source):
                        fast = inspect(source)
                        with patch.object(InferredFlow,"immediate",return_value=None):
                            self.assertEqual(fast,inspect(source))

    def test_summary_cannot_skip_caller_argument_writes(self):
        from tests.test_inferred_constraints import inspect
        for body in ("n","7","((n))","((7))"):
            member = (f"static int tint(int n,int other){{ return {body}; }}"
                      "int f(){int n=1;return §tint(n++,n++)+n§;}")
            result = inspect(member)
            self.assertEqual(result.get("values"),[4 if "n" in body else 10])
            with patch.object(InferredFlow,"immediate",return_value=None):
                self.assertEqual(result,inspect(member))

    def test_guard_dependencies_are_preserved(self):
        self.check("static int hue(int a){if(a<light())return dark(); return 1;}",
                   "hue(5)",4,["7","dark()","4"])

    def test_no_return_on_arithmetic_failure(self):
        view, span = _query("static int hue(int n){return 10/(n-3);}","hue(3)")
        value, sites = _sites(view,span)
        self.assertFalse(value["complete"])
        self.assertNotIn("values",value)
        self.assertEqual(sites,[])

    def test_two_files_two_calls_and_edit(self):
        src = {"Book.java":"class Book { static int go(){ return Ink.tone(3)+Ink.tone(4); } }",
               "Ink.java":"class Ink { static int tone(int n){if(n==3)return 8;return 12;} }"}
        def span(n):
            call = f"Ink.tone({n})"
            start = src["Book.java"].index(call)
            return "Book.java",start,start+len(call)
        v = Inspector(src)
        for n,expected in ((4,12),(3,8),(4,12)):
            result, sites = _sites(v,span(n))
            self.assertEqual(result["values"],[expected])
            self.assertEqual(sites,[("Ink.java",str(expected))])
        v2 = v.updated({**src, "Ink.java":src["Ink.java"].replace("return 8","return 15")})
        self.assertEqual(_sites(v2,span(3))[1],[("Ink.java","15")])
        self.assertEqual(_sites(v,span(3))[1],[("Ink.java","8")])

    def test_legacy_callers_and_results_are_independent(self):
        v, site = _query(_DOTS, "light()")
        existing = v.at(*site,facts="state,integer_constraints,partition_constraints,interproc")
        self.assertEqual(_sites(v,site)[1],[("Print.java","7")])
        self.assertEqual(existing,v.at(*site,facts="state,integer_constraints,partition_constraints,interproc"))
        self.assertNotIn("return",{p["role"] for p in existing["facts"]["state"]["evidence"]})
