"""Drawing lessons, inspected as source only."""
import unittest

from jstring import Inspector
from jstring.correlated import CorrelatedCalls, CorrelatedFlow


def drawing(body, red="return w+2;", blue="return w-3;", params="boolean warm", label="brush.width(w)", *, duplicate=False):
    source = ("// 画笔\nclass Brush { int width(int w){return 90;} }"
              "class Red extends Brush { int width(int w){" + red + "} }"
              "class Blue extends Brush { int width(int w){" + blue + "} }"
              "class Art { int draw(" + params + "){" + body + "} }").encode()
    file = "Art.java"
    sources = {file: source}
    if duplicate:
        sources["Another.java"] = "class Blue extends Brush { int width(int w){return 42;} }"
    view = Inspector(sources)
    start = source.rindex(label.encode())
    node = view.evaluator.exact_node(file, start, start + len(label.encode()))
    method = node
    while method.type != "method_declaration":
        method = method.parent
    resolver = CorrelatedCalls(view.evaluator, unit_for=view._unit)
    flow = CorrelatedFlow(view.evaluator, resolver, view._unit)
    fact = flow.describe("inferred", file, node, view._unit(method, "java"))
    evidence = [(step["role"], source[span["start"]:span["end"]].decode())
                for step in fact["evidence"] for span in [step["byteOffset"]]]
    return fact, evidence


PAIR = "Brush brush=new Red(); int w=4; if(!warm){brush=new Blue(); w=9;}"


class DrawingTests(unittest.TestCase):
    def test_same_value(self):
        fact, proof = drawing(PAIR + "return brush.width(w);")
        self.assertEqual(fact.get("values"), [6], fact)
        self.assertEqual(fact["partitionCount"], 2)
        self.assertFalse(fact["partitionFallback"])
        self.assertEqual([s for role,s in proof if role=="return"], ["w+2","w-3"])
        self.assertEqual([s for role,s in proof if role=="callee"],
                         ["int width(int w){return w+2;}", "int width(int w){return w-3;}"])
        self.assertIn(("call", "brush.width(w)"), proof)

    def test_aliased_before_reassignment(self):
        body = PAIR + "Brush ink=brush; brush=new Brush(); return ink.width(w);"
        fact, proof = drawing(body, red="if(w==4)return (int)'R'; return 77;",
                              blue="return w*2;", label="ink.width(w)")
        self.assertEqual(fact.get("values"), [18,82], fact)
        self.assertEqual([s for role,s in proof if role=="return"], ["(int)'R'", "w*2"])

    def test_early_return(self):
        fact, proof = drawing(PAIR + "if(warm)return 0; return brush.width(w);")
        self.assertEqual(fact.get("values"), [6], fact)
        self.assertEqual([s for role,s in proof if role=="return"], ["w-3"])

    def test_actual_once(self):
        body = PAIR + "int line=brush.width(w++); return line+w;"
        fact, _ = drawing(body, label="line+w")
        self.assertEqual(fact.get("values"), [11,16], fact)

    def test_open_receiver(self):
        body = "Brush brush=warm?new Red():other; int w=9; return brush.width(w);"
        fact, _ = drawing(body, params="boolean warm, Brush other")
        self.assertFalse(fact["complete"], fact)
        self.assertTrue(fact["unresolvedCall"])

    def test_unsupported_override(self):
        fact, _ = drawing(PAIR + "return brush.width(w);", blue="return ++w;")
        self.assertFalse(fact["complete"], fact)
        self.assertTrue(fact["unresolvedCall"])

    def test_work_limit(self):
        body = (PAIR + "if(a)w++; if(b)w++; if(c)w++; " +
                "int line=brush.width(w);" + "line+=brush.width(w);"*4 + "return line;")
        fact, _ = drawing(body, params="boolean warm, boolean a, boolean b, boolean c", label="line")
        self.assertTrue(fact["partitionFallback"], fact)
        self.assertEqual(fact["partitionCount"], 1)
        self.assertFalse(fact.get("values"), fact)

    def test_multiple_providers(self):
        fact, _ = drawing(PAIR + "return brush.width(w);", duplicate=True)
        self.assertFalse(fact["complete"], fact)
        self.assertTrue(fact["unresolvedCall"])

    def test_open_width(self):
        body = "Brush brush=warm?new Red():new Blue(); return brush.width(w);"
        fact, _ = drawing(body, params="boolean warm, int w")
        self.assertFalse(fact.get("values"), fact)

    def test_several_sites_in_one_partition(self):
        body = "Brush brush=w>0?new Red():new Blue(); return brush.width(10);"
        fact, proof = drawing(body, params="int w", label="brush.width(10)")
        self.assertEqual(fact.get("values"), [7,12], fact)
        self.assertEqual([s for role,s in proof if role=="return"], ["w+2","w-3"])
