"""Normal completion, Java constant variables and bounded difference constraints."""
from itertools import product
import unittest

from jstring.dataflow import _Budget
from jstring.difference_bounds import _models, GuardFrame
from jstring.domain import interval
from jstring.inferred_constraints import _masked_values, _shift_values
from tests.test_inferred_constraints import inspect


class NumericGuards(unittest.TestCase):
    def test_conditional_promotion_uses_static_constant_expressions(self):
        for ty,n,member,constant,token in [
                ("byte","x","","-128","byte"), ("byte","x","","128","int"),
                ("byte","x","","300","int"), ("byte","x","","0xffffff80","byte"),
                ("short","x","","1<<15","int"), ("short","x","","0x7fff & 0xffff","short"),
                ("char","x","","'f'+1","char"), ("char","x","","-1","int"),
                ("char","x","","(int)0x100000001L","char"),
                ("byte","x","int cap=64;","cap","int"),
                ("byte","x","final int cap=32*2;","cap","byte"),
                ("byte","x","final int c=16; final int cap=c+32;","cap","byte"),
                ("byte","x","final int cap=20;","(cap<<5)","int")]:
            with self.subTest(ty=ty,member=member,constant=constant):
                for expr in (f"p ? {n} : {constant}", f"p ? {constant} : {n}"):
                    result = inspect(f"long t(boolean p, {ty} {n}){{{member} return §{expr}§;}}")
                    self.assertEqual(result["storageType"],token,result)
                    self.assertEqual(result["complete"],token=="int",result)
        result = inspect("int t(boolean p,byte n){return §p?n:300§;}")
        self.assertEqual(result["interval"],dict(lower=-128,upper=300))

    def test_interior_holes_and_dominating_comparisons(self):
        for code in (
                "if(x==3)return 1; if(x==3)return §x§;",
                "if(x>y)return 1; if(x>y+1 && y<20)return §3§;",
                "if(x>y)return 1; if(y>z)return 2; if(z<x)return §4§;",
                "if(x!=y)return 1; if(y!=x)return §4§;",
                "if(x==2)return 1; if(y==2 && y==x)return §y§;"):
            answer = inspect("int f(int x,int y,int z){"+code+" return 0;}")
            self.assertFalse(answer["complete"],answer)
            self.assertNotIn("interval",answer)

    def test_signed_wrap_exception_is_retained(self):
        for code,expected in (("if(x>y)return 1; if(x>y+1)return §y§;",2**31-1),
                              ("if(x<y)return 1; if(x<y-1)return §y§;",-2**31)):
            row = inspect("int f(int x,int y){"+code+"return 0;}")
            self.assertEqual(row.get("values"),[expected],row)
        row = inspect("int f(int x,int y){if(x>y)return 0; if(x>1L+y)return §3§; return 1;}")
        self.assertFalse(row["complete"],row)

    def test_assumptions_do_not_escape_branch_or_modification(self):
        for expr in ("if(x>y)x=y+2; if(x>y)return §9§;",
                     "if(x>y)return 0; y--; if(x>y)return §9§;",
                     "if(x<y || y<z){if(x>y)return §9§;}",
                     "if(x==4 || x==6) return §9§;",
                     "if(x>y){int k=1;} if(x>y)return §9§;"):
            row = inspect("int f(int x,int y,int z){"+expr+"return 0;}")
            self.assertEqual(row.get("values"),[9],row)

    def test_subtraction_respects_promotion_and_constraints(self):
        row = inspect("int f(short x,short y){if(x>y)return 0;return §x-y§;}")
        self.assertEqual(row["interval"],dict(lower=-65535,upper=0))
        # Subtracting arbitrary int values can wrap in both directions.
        row = inspect("int f(int x,int y){if(x>y)return 0;return §x-y§;}")
        self.assertFalse(row["complete"])

    def test_normal_divisor_and_sparse_projections(self):
        row = inspect("int f(int v){if(v< -4||v>4)return 0;int n=15/v;return §v§;}")
        self.assertEqual(row.get("values"),[-4,-3,-2,-1,1,2,3,4],row)
        for expr,expected in (("v >>> 29",[0,7]),("v & 0x25",[0,1,4,5,32,33,36,37]),
                              ("v << 30",[-2**31,-2**30,0,2**30]),
                              ("(v & 0x15) << 1",[0,2,8,10,32,34,40,42])):
            row = inspect("int f(byte v){return §"+expr+"§;}")
            self.assertEqual(row.get("values"),expected,row)

    def test_modular_cancellation_and_promotion_require_the_same_ring(self):
        for code, expected in [
                ("int x=n++;return §n-x§;",1),
                ("int x=n; n+=7; return §3*n-3*x§;",21),
                ("int y=n; int t=m+n;return §(t-y)-m§;",0),
                ("return §(n+1L)-n§;",1),
                ("return §(n+1)-n§;",1),
                ("long t=n+21L;return §t-(long)n§;",21),
                ("int x=n; n*=3; return §n-3*x§;",0)]:
            row = inspect("long f(int n,int m){"+code+"}")
            self.assertEqual(row.get("values"),[expected],row)
        for code in ["return §(byte)(n+1)-n§;", "int y=n;if(n>3)y++;return §y-n§;",
                     "return §(long)(n+1)-n§;", "return §(n+m)-n§;"]:
            row = inspect("long f(int n,int m){"+code+"}")
            self.assertNotIn("values",row)
        # Widening after the int operation retains the exceptional wrap.
        wide = inspect("long f(int n){return §(long)(n+1)-n§;}")
        if wide["complete"]:
            self.assertLessEqual(wide["interval"]["lower"],1-2**32)
            self.assertGreaterEqual(wide["interval"]["upper"],1)

    def test_word_images_may_collapse_after_a_second_operation(self):
        for expr,expected in (("(1 << x) & 0x54",[0,4,16,64]),
                              ("(1L << x) & 0x100000022L",[0,2,32,2**32]),
                              ("(0x80000000 >>> x) & 0x2a",[0,2,8,32])):
            row = inspect("long f(int x){ return §"+expr+"§; }")
            self.assertEqual(row.get("values"),expected,row)
        plain = inspect("long f(int x){ return §1 << x§; }")
        self.assertNotIn("words",plain)
        self.assertNotIn("values",plain)

    def test_definite_failure_in_a_condition_only_suppresses_its_partition(self):
        for expr, result in (("b || 5/d == 2",9), ("!b || 5%d == 1",3)):
            code = ("int f(int d,boolean b){if(d!=0)return 0;if("+expr+
                    ")return §b ? 9 : 3§;return 0;}")
            row = inspect(code)
            self.assertEqual(row.get("values"),[result],row)
        # Either arm may be optional. A failed arm may not erase another
        # normally completing alternative when the integer is unknown.
        for expr in ("x>0 || 8/d==2", "x>0 ? true : 8/d==2"):
            row = inspect("int f(int d,int x){if(d!=0)return 0;if("+expr+")return §8§;return 0;}")
            if row["complete"]:
                self.assertEqual(row.get("values"),[8],row)
            else:
                self.assertTrue(row["reasons"])

    def test_small_signed_relations_match_concrete_assignments(self):
        # Enumerate signed four-bit words with wraparound. The independent
        # truth uses the integer comparison, without a constraint solver.
        for lo,hi in [(-8,7),(-8,-1),(-2,4),(2,7)]:
            for delta,op in product((-8,-3,-1,0,1,3,7),("<","<=",">",">=","!=","==")):
                guards = ((("x",0,0),"<=",("y",0,0)),(("x",0,0),op,("y",delta,4)))
                frame = GuardFrame({v:interval(lo,hi,()) for v in "xy"},guards_int=guards)
                ids,models = _models(frame,_Budget())
                for x,y in product(range(lo,hi+1),repeat=2):
                    t = (y+delta+8)%16-8
                    expected = x<=y and {"<":x<t, "<=":x<=t, ">":x>t, ">=":x>=t, "!=":x!=t,"==":x==t}[op]
                    values = [0,x,y]
                    self.assertEqual(ids,{None:0,"x":1,"y":2})
                    self.assertEqual(expected, any(all(values[i]-values[j] <= m[i][j]
                                                      for i,j in product(range(3),repeat=2)) for m in models))

    def test_unaffordable_models_return_no_projection(self):
        frame = GuardFrame({"x":interval(-8,7,())},
                           guards_int=tuple((("x",0,0),"!=",(None,k,0)) for k in range(4)))
        self.assertIsNone(_models(frame,_Budget()))

    def test_signed_shift_sets_and_mask_enclosures(self):
        for lo in range(-8,8):
            for hi in range(lo,8):
                xs = range(lo,hi+1)
                a = interval(lo,hi,())
                for k in range(-8,8):
                    for op in ("&","|"):
                        concrete = {x&k if op=="&" else x|k for x in xs}
                        result = _masked_values(op,k,min(concrete),max(concrete),4)
                        if result is not None:
                            self.assertTrue(concrete<=result)
                for op in ("<<",">>",">>>"):
                    b = interval(-1,3,())
                    result = _shift_values(op,a,b,4,_Budget())
                    expected = {((x<<n)+8)%16-8 if op=="<<" else
                                x>>n if op==">>" or n==0 else (x&15)>>n for x in xs for n in range(4)}
                    self.assertEqual(result, expected if len(expected)<=8 else None)
