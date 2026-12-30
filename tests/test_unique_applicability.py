"""A unique Java declaration still needs applicability under strict invocation."""
from unittest import TestCase

from jstring import Evaluator
from jstring.direct_calls import Unresolved
from jstring.inferred_constraints import ApplicationCalls, DeclaredCalls
from tests.test_direct_calls import locate
from tests.test_inferred_constraints import inspect


class UniqueCalls(TestCase):
    def test_cache_preserves_type_depth_and_overload_budgets_separately(self):
        file = "Layout.java"
        for mix, accepted in (("a"*16,True),("a"*17,False),("b"*12,True),("b"*13,False),
                              ("aabb"*4,True),("a"+"b"*12+"aaa",True),
                              ("b"*7+"a"+"b"*6,False),("ab"*8+"a",False)):
            expr = "".join(c+"(" for c in mix)+"1"+")"*len(mix)
            source = ("class Layout { static int a(int x){return x+1;}"
                      "static int b(int x){return x+2;} static int b(boolean x){return -1;}"
                      "int f(){return "+expr+";}}")
            for warm in (False, True):
                with self.subTest(mix=mix,warm=warm):
                    ev = Evaluator({file:source})
                    calls = DeclaredCalls(ev)
                    root = locate(ev,file,expr)
                    nested = locate(ev,file,expr[2:-1])
                    if warm:
                        calls.resolve(file,nested)
                    if accepted:
                        self.assertEqual(calls.resolve(file,root).file,file)
                    else:
                        with self.assertRaisesRegex(Unresolved,"nesting limit"):
                            calls.resolve(file,root)
                    self.assertEqual(calls.resolve(file,nested).file,file)
                    self.assertEqual(calls._searches,0)
                    self.assertEqual(calls._levels,[])

    def test_primitive_applications_are_bounded_independent_of_lookup_order(self):
        file = "Design.java"
        for names,ok in (("x"*32,True), ("x"*33,False), ("y"*12,True), ("y"*13,False),
                         ("yx"*16,True), ("y"*12+"x"+"y"*12,True),
                         ("x"+"y"*13+"x",False), ("y"*13+"x"*16,False)):
            for warm in (False,True):
                for value in ("7","true"):
                    with self.subTest(names=names,warm=warm,value=value):
                        root = "".join(n+"(" for n in names)+value+")"*len(names)
                        code = ("class Design{static int x(int i){return i;} static int y(int i){return i;}"
                                "static long y(long i){return i;} int f(){return "+root+";}}")
                        ev = Evaluator({file:code})
                        calls = ApplicationCalls(ev)
                        if warm:
                            for i in reversed(range(1,len(names))):
                                try:
                                    calls.resolve(file,locate(ev,file,root[2*i:-i]))
                                except Unresolved:
                                    pass
                        node = locate(ev,file,root)
                        if ok and value=="7":
                            self.assertEqual(calls.resolve(file,node).file,file)
                        else:
                            with self.assertRaises(Unresolved):
                                calls.resolve(file,node)

    def test_repeated_lexical_calls_do_not_imply_a_recursive_frame(self):
        text = "static int lift(int n){return n+1;} int f(){return §"+"lift("*24+"1"+")"*24+"§;}"
        r = inspect(text)
        self.assertEqual(r.get("values"),[25])
        self.assertEqual(sum(v["role"]=="call" for v in r["evidence"]),24)

    def check(self, formal,actual,accepted):
        source = ("static int width("+formal+" value){ return 8; }"
                  "int size(boolean p,boolean q,byte b,short s,char c,int x,long t,float f,double d){"
                  "return §width("+actual+")§;}")
        a = inspect(source)
        roles = {e["role"] for e in a["evidence"]}
        if accepted:
            self.assertEqual(a.get("storageType"),"int",a)
            self.assertEqual(a.get("values"),[8],a)
            self.assertTrue({"return","call","callee"}<=roles)
        else:
            self.assertFalse(a["complete"])
            self.assertNotIn("values",a)
            self.assertNotIn("interval",a)
            self.assertFalse({"return","callee"} & roles)
            self.assertTrue(a["unresolvedCall"])

    def test_primitive_identity_and_widening_table(self):
        # Written explicitly from JLS 5.1.2, not the tool's dispatch table.
        accepts = {"byte":"b","short":"bs","char":"c","int":"bscx","long":"bscxt",
                   "float":"bscxtf","double":"bscxtfd","boolean":"p"}
        for target,possible in accepts.items():
            for expr in "pbscxtfd":
                with self.subTest(target=target,expr=expr):
                    self.check(target,expr,expr in possible)

    def test_strict_conversion_precedes_boxing_and_keeps_exact_string_lookup(self):
        for ref in ("Object","Integer","java.lang.Number","String"):
            calls = (f"static int width({ref} a){{return 3;}}"
                     "static int width(long a){return 5;} static int width(float a){return 9;}")
            for actual in ("1","(char)5","(short)12","(byte)42","8L"):
                with self.subTest(ref=ref,actual=actual):
                    self.assertEqual(inspect(calls+"int f(){return §width("+actual+")§;}").get("values"),[5])
        self.assertEqual(inspect(calls+'int f(){return §width("sky")§;}').get("values"),[3])
        for head in ("Object","Integer"):
            no_box = inspect(f"static int width({head} a){{return 3;}} int f(){{return §width(1)§;}}")
            self.assertFalse(no_box["complete"],no_box)

    def test_conversion_for_dispatch_never_guarantees_value_precision(self):
        for kind, literal, pivot, dest in (("float","16777217","16777216","int"),
                                            ("double","9007199254740993L","9007199254740992L","long")):
            for expr in (f"({dest})n",f"n > {pivot} ? 5 : 9"):
                source = (f"static long scale({kind} n){{return {expr};}}"
                          f"long size(){{return §scale({literal})§;}}")
                a = inspect(source)
                self.assertFalse(a["unresolvedCall"])
                expected = 9 if "?" in expr else int(pivot.rstrip("L"))
                if "values" in a:
                    self.assertIn(expected,a["values"],a)
                if "interval" in a:
                    self.assertLessEqual(a["interval"]["lower"],expected,a)
                    self.assertGreaterEqual(a["interval"]["upper"],expected,a)
                self.assertIn("return",{s["role"] for s in a["evidence"]})

    def test_primitive_operands_are_checked_even_if_they_are_discarded(self):
        for expr in ("(int)p","(float)q","(long)(!p)","x?1:2","p ? 1 : true","(boolean)x",
                     "(~d)","f & 2","p + d"):
            with self.subTest(expr=expr):
                self.check("double",expr,False)
        for expr in ("f","-f","1.0f","+1.0f","(float)d","p?x:f","(b + f) % t"):
            with self.subTest(expr=expr):
                self.check("float",expr,True)
                self.check("int",expr,False)
        self.check("boolean","(boolean)x",False)
        self.check("boolean","d < f",True)

    def test_conditional_and_promoted_operands(self):
        for expr,accepted in (("b",True),("1",False),("(byte)5",True),("+b",False),
                              ("(p?b:s)",True),("p?b:c",False),("s+0",False),
                              ("p?(short)2:13",True),("p?(short)2:320000",False),
                              ("x<<1L",False),("(short)(t+1L)",True)):
            with self.subTest(expr=expr):
                self.check("short",expr,accepted)

    def test_boolean_expression_operands(self):
        for expr in ("!p","!!q","(b<x) && !q","p == q","(p||q) ^ p","p ? q : !q",
                     "(x<0) | (x>2)","(t>>>1)!=0"):
            with self.subTest(expr=expr):
                self.check("boolean",expr,True)
                self.check("int",expr,False)
        for bad in ("p + q","p & 1","x || q","!x"):
            self.check("boolean",bad,False)
