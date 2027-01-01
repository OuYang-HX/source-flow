from copy import deepcopy
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_queue import select


PATH = "Draw.java"
FACT = "argument_dependency"
OPTS = dict(entry="sketch", inputMask=1, outputMask=1, storage="fields", writes="local")
TEMPLATE = """class Pen { int shade; }
class Draw {
    static void fill(Pen p, int v) { p.shade=v; }
    static void sketch(int x,int y) {
        Pen a=new Pen();
        Pen b=new Pen();
        fill(b,x);
        draw(a.shade);
    }
}
"""


def query(text=TEMPLATE, **updates):
    start = text.index("draw(")
    q = Request(PATH, start, text.index(";", start), FACT, dict(OPTS, **updates))
    return Inspector({PATH:text}).decide(q).to_dict()["answer"]["facts"][FACT]


def page():
    start = TEMPLATE.index("draw(")
    end = TEMPLATE.index(";", start)
    hit = dict(file=PATH, ruleId="draw", text=TEMPLATE[start:end], range=dict(byteOffset=dict(start=start,end=end)))
    return review(None, {PATH:TEMPLATE.encode()}, [hit], whole_match=True, facts=FACT, contract=OPTS)


class FieldInitialValues(TestCase):
    def test_disjoint_fresh_initial_value_and_alias(self):
        f = query()
        self.assertEqual(f["dependencies"], [0], f)
        self.assertEqual((f["nodes"][1]["kind"], f["nodes"][1]["initial"]), ("default-value", "zero"))
        self.assertEqual(f["nodes"][1]["allocation"], f["nodes"][0]["allocation"])
        self.assertEqual(f["nodes"][1]["site"]["line"], 1)
        aliased = query(TEMPLATE.replace("b=new Pen()", "b=a"))
        self.assertEqual(aliased["dependencies"], [1])
        self.assertEqual(aliased["writeCount"], 1)
        self.assertFalse(any(n["kind"] == "default-value" for n in aliased["nodes"]))

    def test_initializer_alternatives_on_an_unwritten_arm(self):
        text = TEMPLATE.replace("fill(b,x);", "if(y>0){a.shade=x;}")
        f = query(text, conditions="definitions")
        self.assertEqual((f["valueDependencies"], f["conditionDependencies"]), ([1],[2]))
        self.assertEqual(sum(r["kind"] == "default-value" for r in f["nodes"]), 1)
        self.assertEqual(query(text.replace("draw(", "a.shade=y;draw("), conditions="definitions")["dependencies"], [2])

    def test_no_unjustified_defaults(self):
        for change in ("int shade=5;", "int shade; Pen(){}", "int shade; {shade=4;}",
                       "int shade; void ink(){}", "static int shade;", "volatile int shade;", "int shade[];"):
            self.assertEqual(query(TEMPLATE.replace("int shade;", change))["comparison"], "unknown", change)
        self.assertEqual(query(TEMPLATE.replace("class Pen {", "class Pen extends Tool {"))["comparison"], "unknown")
        self.assertEqual(query(TEMPLATE.replace("fill(b,x);", "unknown(a,x);"))["comparison"], "unknown")

    def test_typed_defaults_for_plain_boolean_and_reference_fields(self):
        src = TEMPLATE.replace("fill(b,x);", "").replace("p.shade=v;", "")
        for kind, expected in (("boolean","false"), ("String","null")):
            r = query(src.replace("int shade", kind+" shade"))
            self.assertEqual(r["nodes"][1]["initial"], expected)

    def test_recheck_allocation_and_definition(self):
        data = page()
        self.assertFalse(select(data, "argument-dependency")[0])
        for mutate in (lambda n: n[1].update(initial=0),
                       lambda n: n[1].pop("allocation"),
                       lambda n: n[1].update(allocation=n[0]["receiver"]),
                       lambda n: n[0]["edges"][0].update(definition=n[0]["receiver"])):
            p = deepcopy(data)
            mutate(p["items"][0]["after"]["facts"][FACT]["nodes"])
            self.assertTrue(select(p, "argument-dependency")[0])
