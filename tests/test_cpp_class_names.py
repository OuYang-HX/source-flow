from copy import deepcopy
from unittest import TestCase

from jstring.review_queue import select
from tests.test_class_hierarchy import ask, page, QUEUE, FACT

SHAPE = "struct Sketch { virtual ~Sketch() = default; };\n"
SOLID = "struct Shape : P { virtual void line() {} }"
ALIAS = SHAPE+"template<class P> "+SOLID+";\nusing Ink = Shape<Sketch>;\nInk grey;\n"


class ClassNames(TestCase):
    def test_namespace_shadowing_is_lexical(self):
        decl = "struct Box : Sketch { virtual void f(); }"
        prefix = SHAPE+"namespace Cards { "
        suffix = decl+"; }\n"
        self.assertEqual(ask(prefix+suffix,decl)["comparison"],"absent")
        self.assertEqual(ask(prefix+"struct Sketch {}; "+suffix,decl)["comparison"],"present")
        self.assertEqual(ask(prefix+"struct Sketch; "+suffix,decl)["comparison"],"unknown")
        self.assertEqual(ask(prefix+"struct Sketch; "+suffix+"struct Sketch {};",decl)["comparison"],"unknown")
        self.assertEqual(ask(prefix+"namespace More { "+decl+"; }}",decl)["comparison"],"unknown")

    def test_forward_selection_and_unique_definition(self):
        text = SHAPE+"namespace Cards { struct Arc;\nstruct\nArc : Sketch {}; }\n"
        f = ask(text,"struct Arc")
        cls = f["classes"][f["selection"]]
        self.assertEqual(f["site"],cls["forward"])
        self.assertNotEqual(f["site"],cls["declaration"])
        self.assertFalse(select(page(text,"struct Arc"),QUEUE)[0])
        self.assertEqual(ask(text+"struct Foo;","struct Foo")["comparison"],"unknown")

    def test_direct_and_aliased_same_argument(self):
        f = ask(ALIAS+"Shape<Sketch> pen;\n",SOLID)
        instance = f["classes"][f["selection"]]["instance"]
        self.assertEqual((instance["argument"],instance["dependent"]),(0,[0]))
        self.assertIsNotNone(instance["uses"][0]["alias"])
        self.assertIsNone(instance["uses"][1]["alias"])
        self.assertTrue(f["virtualDestructor"])
        self.assertFalse(select(page(ALIAS,SOLID),QUEUE)[0])
        unrelated = ALIAS.replace(" : P"," : Sketch").replace("<Sketch>","<int>")
        self.assertEqual(ask(unrelated,SOLID.replace(" : P"," : Sketch"))["comparison"],"absent")

    def test_unsupported_instantiation_or_binding(self):
        for text in (ALIAS.split("Ink grey")[0], ALIAS.replace("Sketch>","int>"),
                     ALIAS+"struct Dot {}; Shape<Dot> blue;", ALIAS.replace("class P","class P, class V"),
                     ALIAS.replace("Ink grey;","Ink *grey;"),ALIAS.replace("Sketch>","Lost>"),
                     ALIAS.replace("Ink grey;","using Second = Ink; Second grey;")):
            self.assertEqual(ask(text,SOLID)["comparison"],"unknown")
            self.assertTrue(select(page(text,SOLID),QUEUE)[0])

    def test_invalid_substitution_proof_stays(self):
        report = page(ALIAS,SOLID)
        for edit in (lambda x:x.update(argument=True),lambda x:x.update(dependent=[1]),
                     lambda x:x.update(uses=[]),lambda x:x["uses"][0].update(alias=False),
                     lambda x:x["uses"][0]["object"].update(file="Else.cpp")):
            sample = deepcopy(report)
            proof = sample["items"][0]["after"]["facts"][FACT]
            edit(proof["classes"][1]["instance"])
            self.assertTrue(select(sample,QUEUE)[0])
