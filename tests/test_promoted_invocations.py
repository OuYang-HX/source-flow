"""Static invocation conversion at a Java numeric conditional, never runtime ranking."""
import unittest

from tests.test_inferred_constraints import inspect, marked

CANDIDATES = ("static int mark(byte n){return 10;} static int mark(short n){return 20;} "
              "static int mark(char n){return 30;} static int mark(int n){return 40;} "
              "static int mark(long n){return 50;} ")


def invoke(expr,prelude=""):
    return inspect(CANDIDATES+"int f(boolean b,byte k,short t,char h,int u,long w){"
                   +prelude+"return §mark("+expr+")§;}")


class PromotedInvocations(unittest.TestCase):
    def test_narrowable_integral_constant_and_not_just_a_singleton(self):
        for text,expr,answer in [
                ("","b?k:t",20), ("","b?h:t",40), ("","b? k : (int)129",40),
                ("","b? 5 : h",30), ("","b ? t : 40000",40), ("","b ? 8L : t",50),
                ("","b ? (byte)4 : 2*15",10), ("","b ? u : k",40),
                ("final int m=8*9;","b?m:k",10),("int m=8*9;","b?m:k",40),
                ("final int m=u;","b?m:k",40),("","b ? (k+1): t",40),
                ("","b ? ((long)k << 4) : 1",50)]:
            with self.subTest(text=text,expr=expr):
                row = invoke(expr,text)
                self.assertEqual(row.get("values"),[answer],row)
                self.assertFalse(row["unresolvedCall"])
                self.assertEqual({e["role"] for e in row["evidence"]} & {"call","callee"},{"call","callee"})

    def test_whole_expression_rank_and_other_arguments(self):
        methods = ("static int square(short x, int n){return 4;}"
                   "static int square(int x, int n){return 5;} "
                   "static int square(long x, long n){return 6;}")
        for args,expected in (("(p ? b : s),a",4), ("(p ? b : s)<<1L,a",5),
                              ("(p ? b : s)<<1, (p?1L:a)",6)):
            row = inspect(methods+"int f(boolean p,byte b,short s,int a){return §square("+args+")§;}")
            self.assertEqual(row.get("values"),[expected],row)

    def test_nested_calls_and_unresolved_or_ambiguous_signatures(self):
        r = invoke("b ? mark(b ? k : 4) : k")
        self.assertEqual(r.get("values"),[40],r)
        for declarations, expr in [
            ("static int m(int a,long b){return 4;} static int m(long a,int b){return 5;}","m(p ? 0 : k,1)"),
            ("static int m(int a){return 4;} static int m(int... b){return 6;}","m(p ? 0 : k)"),
            ("static int m(byte a){return 4;} static int m(int a){return 6;}","m(p ? missing() : k)")]:
            row = inspect(declarations+"int f(boolean p,byte k){ return §"+expr+"§;}")
            self.assertFalse(row["complete"],row)
            self.assertNotIn("values",row)

    def test_edited_declaration_rebinds_without_changing_the_selection(self):
        wrap = ("class Canvas { static int f(boolean b,byte k){return §Ink.mark(b?k:7)§;} }")
        symbols = "class Ink { "+CANDIDATES+" }"
        view,key = marked(wrap, "Canvas.java", **{"Ink.java":symbols})
        def get(v):
            return v.at(*key,facts="inferred_constraints")["facts"]["inferred_constraints"]
        self.assertEqual(get(view).get("values"),[10])
        sources = {"Canvas.java":wrap.replace("§",""),"Ink.java":symbols.replace("return 10","return 11")}
        new = view.updated(sources)
        self.assertEqual(get(new).get("values"),[11])
        self.assertEqual(get(view).get("values"),[10])
