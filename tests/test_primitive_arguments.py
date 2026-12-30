"""Source-level conversions in Java method arguments. No compiler invocation."""
from unittest import TestCase

from jstring import Inspector
from jstring.direct_calls import Unresolved
from jstring.java_literals import character, floating
from tests.test_inferred_constraints import inspect


def token(source):
    before = "class A { void mark(){ pen("
    whole = before+source+"); } }"
    view = Inspector({"A.java":whole})
    return view.evaluator.exact_node("A.java",len(before),len((before+source).encode()))


class PrimitiveTokens(TestCase):
    def test_float_and_double_rounding_at_subnormal_and_finite_boundaries(self):
        for text,expected in (
                ("0.0",("double",0,0)),("0e99999f",("float",0,0)),
                ("0x1p-149F",("float",1,-149)),("1.4e-45f",("float",1,-149)),
                ("0x1p-1074",("double",1,-1074)),("4.9e-324D",("double",1,-1074)),
                ("0x1.fffffep127f",("float",2**24-1,104)),
                ("0x1.fffffffffffffp1023",("double",2**53-1,971)),
                ("0x1.8p-149f",("float",2,-149)),
                ("16777217.0f",("float",2**23,1)),
                ("16777219.0f",("float",2**23+2,1))):
            with self.subTest(text=text):
                self.assertEqual(floating(token(text)),expected)

        for text in ("0x1p-150f","0x1.ffffffp127f","0x1p-1075","0x1.fffffffffffff8p1023",
                     "9e-99999","1.0e+500f","3.4028236e38f"):
            with self.subTest(text=text),self.assertRaises(Unresolved):
                floating(token(text))

    def test_character_has_one_utf16_unit(self):
        for letter,expected in (("红",ord("红")),("b",98),(r"\n",10),(r"\377",255),(r"\s",32),(r"\'",39)):
            with self.subTest(letter=letter):
                self.assertEqual(character(token("'"+letter+"'")),expected)
        for invalid in ("two","🎨",r"\477",r"\q"):
            with self.subTest(letter=invalid),self.assertRaises(Unresolved):
                character(token("'"+invalid+"'"))


class InvocationInputs(TestCase):
    def check(self, prelude, expr, ok, formal="int"):
        source = (f"static int tile({formal} arg){{return 9;}}"
                  "int draw(boolean flag){"+prelude+"return §tile("+expr+")§;}")
        row = inspect(source)
        if ok:
            self.assertEqual(row.get("values"),[9],row)
        else:
            self.assertFalse(row["complete"],row)
            self.assertFalse("values" in row or "interval" in row,row)
            self.assertTrue({"return","callee"}.isdisjoint(s["role"] for s in row["evidence"]))

    def test_definite_assignment_before_consuming_a_local(self):
        for prelude,ok in (("int t;",False),("int t; if(flag)t=0;",False),("int t; t=3;",True),
                           ("int t; if(flag)t=3; else t=7;",True),("int t=4;",True)):
            for expr in ("t","t++","--t","t += 1"):
                with self.subTest(prelude=prelude,expr=expr):
                    self.check(prelude,expr,ok)
        self.check("int t;","t=3",True)
        for expr in ("t=1","t++","t |= 1"):
            self.check("final int t=7;",expr,False)
        self.check("final int t=7;","t",True)

    def test_assignment_and_invocation_have_distinct_conversion_sets(self):
        for expr,ok in (("1",False),("t=1",True),("t=127",True),("t=128",False),("t=(byte)128",True),
                        ("t+=230",True),("t=(short)12",True),("t=128L",False),("t&=true",False)):
            with self.subTest(expr=expr):
                self.check("byte t=0;",expr,ok,"byte")
        for expr in ("t=true","t+=false","t=1L","t=unknown()","t=tile(true)"):
            self.check("int t=1;",expr,False)

    def test_assignment_lhs_is_distinct_from_an_input_read(self):
        self.check("int t;","t=t+1",False)
        self.check("int t;","t=flag ? 1 : 2",True)
        self.check("int t;","flag ? t : 3",False)

    def test_conditional_constant_type_is_independent_of_the_chosen_arm(self):
        for nested,ok in (("!false ? 127 : 128",True),("2>3 ? 127 : 128",False),
                          ("flag ? 1 : 2",False),("(int)-0.0",True),("(int)127.99",True),
                          ("(int)127.99999999f",False),("(int)0x1p9",False),
                          ("(int)-1e25",False),("(int)0x1.fp2f",True)):
            with self.subTest(expr=nested):
                self.check("",f"true ? (byte)1 : ({nested})",ok,"byte")
        self.check("final boolean enabled=true;","flag?(byte)3:(enabled ? 4:500)",True,"byte")

    def test_invalid_tokens_cannot_select_an_unused_formal(self):
        for expr in ("1e999f","0x1p-2000f","1e-400","'AB'","'🎨'"):
            self.check("",expr,False,"double")
        self.check("","-0x1.08p-4f",True,"float")
        self.check("","0x1.08p-4",False,"float")
