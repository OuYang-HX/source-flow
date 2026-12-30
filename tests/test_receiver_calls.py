"""Lexical type lookup, overload selection and dynamic dispatch have separate proofs."""
from collections import Counter
import unittest

from jstring import Inspector


def response(files, label, file="Drawing.java"):
    code = files[file].encode()
    begin = code.rindex(label.encode())
    view = Inspector(files)
    facts = view.at(file,begin,begin+len(label.encode()),facts="inferred_constraints")
    return facts["facts"]["inferred_constraints"]


def fragment(files, record):
    span = record["byteOffset"]
    return files[record["file"]].encode()[span["start"]:span["end"]].decode()


def canvas(caller, declarations="", params="", *, intro=""):
    return {"Drawing.java": ("// 色\n"+declarations+"\nclass Drawing { "+intro+
                             " int draw("+params+") { "+caller+" } }")}


class ReceiverResolution(unittest.TestCase):
    def correct(self,files,label,value,method):
        fact = response(files,label)
        self.assertTrue(fact["complete"],fact)
        self.assertEqual(fact["values"],[value])
        self.assertEqual(fact["interval"],{"lower":value,"upper":value})
        self.assertEqual(fact["storageType"],"int")
        roles = [(s["role"],fragment(files,s)) for s in fact["evidence"]]
        self.assertIn(("call",label),roles)
        self.assertIn(("callee",method),roles)
        self.assertEqual(sum(k=="callee" for k,t in roles),1)
        return roles

    def uncertain(self,files,label):
        f = response(files,label)
        self.assertFalse(f["complete"],f)
        self.assertFalse(f.get("values"))
        self.assertTrue(f["reasons"])

    def test_value_names_are_not_types_at_a_type_annotation(self):
        method = "int level(){return 37;}"
        classes = ("final class Mist { "+method+" } final class Sun { static int level(){return 4;} }")
        for caller,params in [("","Mist Sun"),("Mist Sun = new Mist();",""),
                              ("Mist Mist = new Mist(); var Sun = Mist;","")]:
            files = canvas(caller+"return Sun.level();",classes,params)
            roles = self.correct(files,"Sun.level()",37,method)
            self.assertIn(("receiver","Sun"),roles)
            self.assertIn(("receiver declaration","Sun"),roles)
            self.assertIn(("receiver type","Mist"),roles)
        source = canvas("{ Mist Sun = new Mist(); } return Sun.level();", classes)
        self.correct(source,"Sun.level()",4,"static int level(){return 4;}")
        source = canvas("int v=Sun.level(); Mist Sun = new Mist(); return v;",classes)
        self.correct(source,"Sun.level()",4,"static int level(){return 4;}")

    def test_fields_in_instance_and_static_contexts(self):
        m = "final int rank(){return 27;}"
        declarations = "class Colour {"+m+"} class Tone {static int rank(){return 8;}}"
        intro = "final Colour Tone = new Colour();"
        for key,params in (("Tone",""),("this.Tone","Tone Tone")):
            call = key+".rank()"
            files = canvas("return "+call+";",declarations,params,intro=intro)
            roles = self.correct(files,call,27,m)
            self.assertIn(("receiver declaration","Tone"),roles)
        files = canvas("return Other.paper.rank();",declarations+" class Other { static Colour paper; }")
        self.correct(files,"Other.paper.rank()",27,m)
        files = canvas("return Other.paper.rank();",declarations+" class Other { private static Colour paper; }")
        self.uncertain(files,"Other.paper.rank()")

    def test_static_single_import_and_qualified_package(self):
        m = "public static int hue(){return 13;}"
        files = {"tone/Ink.java":"package tone; public class Ink { "+m+" }",
                 "page/Ink.java":"package page; public class Ink { public static int hue(){return 18;} }"}
        for imports,prefix in [("import tone.Ink;","Ink"),("import neutral.*; import tone.Ink;","Ink"),("","tone.Ink")]:
            call = prefix+".hue()"
            files["Drawing.java"] = "package page; "+imports+" class Drawing { int area(){return "+call+";} }"
            self.correct(files,call,13,m)
        files["Drawing.java"] = ("package other; import tone.*; import page.*; "+
                                 "class Drawing { int area(){return Ink.hue();} }")
        self.uncertain(files,"Ink.hue()")

    def test_overloading_precedes_runtime_selection(self):
        base = "class Tool { int tone(long x){return 10;} static int code(){return 2;} }"
        method = "int tone(long x){return 17;}"
        child = ("class Crayon extends Tool {"+method+
                 " int tone(int x){return 42;} static int code(){return 8;} }")
        files = canvas("Tool t=new Crayon(); return t.tone(4);",base+child)
        roles = self.correct(files,"t.tone(4)",17,method)
        self.assertIn(("compile-time method","int tone(long x){return 10;}"),roles)
        self.correct(canvas("Tool t=new Crayon(); return t.code();",base+child),
                     "t.code()",2,"static int code(){return 2;}")
        self.uncertain(canvas("return t.tone(4);",base+child,"Tool t"),"t.tone(4)")
        self.correct(canvas("return new Crayon().tone(4);",base+child),
                     "new Crayon().tone(4)",42,"int tone(int x){return 42;}")

    def test_copy_keeps_its_own_definition_across_a_later_write(self):
        m = "int hue(){return 5;}"
        text = "class Blue { "+m+" } class Red extends Blue { int hue(){return 21;} }"
        files = canvas("Blue a = new Blue(); Blue b = a; a = new Red(); return b.hue();",text)
        self.correct(files,"b.hue()",5,m)
        files = canvas("Blue a; a = new Red(); return a.hue();",text)
        self.correct(files,"a.hue()",21,"int hue(){return 21;}")
        files = canvas("Blue a=new Blue(); if(change) a=new Red(); return a.hue();",text,"boolean change")
        self.uncertain(files,"a.hue()")

    def test_qualified_static_calls_discard_the_reference_value(self):
        m = "static int rank(){return 32;}"
        text = "class Ink { "+m+" final int part(){return 9;} }"
        self.correct(canvas("Ink t = null; return t.rank();",text),"t.rank()",32,m)
        self.uncertain(canvas("Ink t = null; return t.part();",text),"t.part()")

    def test_non_void_missing_value_and_ambiguous_scopes(self):
        bad = "class Numbers { static int area(){return;} }"
        files = canvas("return Numbers.area();",bad)
        result = response(files,"Numbers.area()")
        self.assertFalse(result["complete"])
        self.assertTrue(result["unresolvedCall"])
        self.assertFalse({"call","return","callee"} & {s["role"] for s in result["evidence"]})
        method = "static int area(){return 12;}"
        for classes in ("class Numbers {"+method+"} class Numbers {"+method+"}",
                        "class Numbers extends Missing {"+method+"}",
                        "class Numbers extends Canvas {"+method+"} class Canvas extends Numbers {}"):
            self.uncertain(canvas("return Numbers.area();",classes),"Numbers.area()")

    def test_budget_and_no_resolution_from_stale_snapshot(self):
        method = "int hue(){return 17;}"
        classes = "final class Ink{"+method+"}"
        chain = "Ink i0=new Ink(); "+"".join("Ink i%d=i%d; "%(i,i-1) for i in range(1,21))
        self.uncertain(canvas(chain+"return i20.hue();",classes),"i20.hue()")
        files = canvas("return pen.hue();",classes,"Ink pen")
        view = Inspector(files)
        new = view.updated({"Drawing.java":files["Drawing.java"].replace("17","71")})
        p = files["Drawing.java"].encode().index(b"pen.hue()")
        for inspector,n in ((view,17),(new,71),(view,17)):
            r = inspector.at("Drawing.java",p,p+9,facts="inferred_constraints")
            fact = r["facts"]["inferred_constraints"]
            self.assertEqual(fact["values"],[n])
            self.assertEqual(Counter(s["role"] for s in fact["evidence"])["receiver declaration"],1)
            fact["evidence"].clear()
