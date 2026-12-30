"""A single immutable return node, on a precise declared input domain."""
import unittest

from jstring import Inspector


def selection(ext, text, token, *, view=None, fact="guarded_events", **options):
    file = "paint." + ext
    start = text.encode().index(token.encode())
    end = start + len(token.encode())
    clause = dict(events=[dict(start=start,end=end,next=[1,1])], initial=0, allowed=[1],
                  phase="after", **options)
    return (view or Inspector({file:text})).assess(file,start,end,fact=fact,contract=clause)["facts"][fact]


class GuardedReturns(unittest.TestCase):
    def test_go_single_literal(self):
        code = "package paint\nfunc pick(f bool) int { if f { return 9 }; return 7 }"
        for operand,flag in (("9",True),("7",False)):
            fact = selection("go",code,"return "+operand)
            self.assertTrue(fact["complete"],fact["reasons"])
            self.assertEqual((fact["inputCount"],fact["reachedInputs"]),(2,1))
            self.assertEqual(fact["witnesses"][0]["inputs"],[flag])
        for expr in ("8, 5","other()","f","3 + 6"):
            src = code.replace("return 9","return "+expr)
            self.assertFalse(selection("go",src,"return 7")["complete"])

    def test_javascript_assumption_does_not_leak(self):
        code = "function pick(f,g){ if(f){ if(g){return 2;} } return 1; }"
        for reverse in (False,True):
            view = Inspector({"paint.js":code})
            def read(yes):
                extra = dict(booleanInputs=True) if yes else {}
                return selection("js",code,"return 2;",view=view,**extra)
            old = read(reverse)
            current = read(not reverse)
            self.assertEqual(old,read(reverse))
            self.assertEqual(current,read(not reverse))
            strict,annotated = (current,old) if reverse else (old,current)
            self.assertFalse(strict["complete"])
            self.assertTrue(annotated["complete"],annotated["reasons"])
            self.assertEqual((annotated["inputCount"],annotated["reachedInputs"]),(4,1))
            self.assertIn("JavaScript"," ".join(annotated["assumptions"]))
            self.assertEqual(annotated["witnesses"][0]["inputs"],[True,True])
        for value in (False,1,"true",None):
            with self.assertRaises(ValueError):
                selection("js",code,"return 2;",booleanInputs=value)
        with self.assertRaises(ValueError):
            selection("js",code,"return 2;",fact="event_protocol",booleanInputs=True)
        with self.assertRaises(ValueError):
            selection("ts",code,"return 2;",booleanInputs=True)

    def test_nonscalar_inputs_and_mutations(self):
        for form in ("f=true","[f]","{f}","...f","f,f","arguments","eval"):
            text = "function pick("+form+"){if(f){return 1;}return 3;}"
            self.assertFalse(selection("js",text,"return 1;",booleanInputs=True)["complete"],form)
        for action in ("f=false;", "let a=read();", "if (f) {let f=true;}"):
            text = "function pick(f){"+action+"if(f){return 1;}return 3;}"
            self.assertFalse(selection("js",text,"return 1;",booleanInputs=True)["complete"],action)

    def test_rust_literal_transfer_remains_local_to_guarded_contract(self):
        template = "fn pick(f:bool) -> i32 {if f {return 21;} return 9;}"
        for token in ("return 21","return 21;"):
            fact = selection("rs",template,token)
            self.assertTrue(fact["complete"],fact["reasons"])
            self.assertEqual((fact["inputCount"],fact["reachedInputs"]),(2,1))
            self.assertEqual(fact["witnesses"][0]["inputs"],[True])
            other = selection("rs",template,token,fact="event_protocol")
            self.assertFalse(other["complete"])
        for expr in ("other()","true","f","1+4","2i32","-4","9999999"):
            record = selection("rs",template.replace("return 9","return "+expr),"return 21")
            self.assertFalse(record["complete"],expr)
        for kind,val,ok in (("u8","255",True),("u8","256",False),("i8","127",True),("i8","128",False)):
            record = selection("rs",template.replace("i32",kind).replace("return 9","return "+val),"return 21")
            self.assertEqual(record["complete"],ok)
        text = "fn pick(f:bool) -> bool { if f { return false; } return true; }"
        self.assertTrue(selection("rs",text,"return false")["complete"])
