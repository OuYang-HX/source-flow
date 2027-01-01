"""Declaration agreement in closed drawing lessons."""

import unittest

from jstring.engine import Evaluator
from jstring.result_consensus import ConsensusResults
from jstring.result_owners import ResultOwners


def _lesson(source, **others):
    file = "Studio.java"
    ev = Evaluator({file: source, **{key + ".java": val for key, val in others.items()}})
    root = ev.root_of(file)
    if root.has_error:
        raise AssertionError(root)
    method = None
    calls = []
    stack = [root]
    while stack:
        node = stack.pop()
        if node.type == "method_declaration" and node.child_by_field_name("name").text == b"paint":
            method = node
        if node.type == "method_invocation":
            calls.append(node)
        stack.extend(reversed(node.named_children))
    if not calls or not method:
        raise AssertionError(source)
    return ConsensusResults(ResultOwners(ev), file, method), calls


class ResultConsensusTest(unittest.TestCase):
    def test_source_order_and_abstract_parent(self):
        source = """package art;
            abstract class Studio extends Sheet {
                double tone(long a) { return 1; }
                float tone(float b) { return 2; }
                void paint() { tone(3); this.tone(4); super.tone(1); }
            }"""
        sheet = """package art;
            abstract class Sheet {
                abstract int tone(int a);
                long tone(double b) { return 2; }
                void tone() {}
            }"""
        index, calls = _lesson(source, Sheet=sheet)
        self.assertEqual(len(calls), 3)
        for call, start in zip(calls, (0, 0, 2)):
            result, evidence, reason = index.classify(call)
            self.assertEqual((result, reason), ("value", None))
            self.assertEqual([node.text for node in evidence],
                             [b"double", b"float", b"int", b"long"][start:])
            self.assertEqual(evidence[-2].start_byte, sheet.encode().index(b"int tone"))
            self.assertEqual(index.classify(call), (result, evidence, reason))

    def test_cross_file_receivers(self):
        source = """package room;
            import colors.Brush;
            class Studio {
                void paint(Brush pen) {
                    Brush.mix(2);
                    new Brush().stroke();
                    pen.stroke();
                    Brush tip = new Brush();
                    tip.stroke();
                }
            }"""
        brush = """package colors;
            public class Brush {
                public static void mix(int a) {}
                public static void mix(long a) {}
                public int stroke() { return 1; }
            }"""
        index, calls = _lesson(source, Brush=brush)
        answers = [index.classify(call) for call in calls]
        self.assertEqual([a[0] for a in answers], ["void", "value", "value", "value"])
        self.assertEqual([len(a[1]) for a in answers], [2, 1, 1, 1])
        self.assertTrue(all(a[2] is None for a in answers))

    def test_block_visibility_and_disjoint_names(self):
        index, calls = _lesson("""
            class Ink { int shade() { return 1; } }
            class Wash { void shade() {} }
            class Studio {
                void paint() {
                    { Ink pen = new Ink(); pen.shade(); }
                    pen.shade();
                    { Wash pen = new Wash(); pen.shade(); }
                }
            }""")
        self.assertEqual([index.classify(c)[0] for c in calls], ["value", "unknown", "void"])

    def test_declaration_types_survive_independent_control_regions(self):
        index, calls = _lesson("""
            class Ink { int hue(){return 0;} static void wash(){} }
            class Studio {
                void paint(Ink pen, Ink[] jars, int tone){
                    try { pen.hue(); }
                    catch (Exception problem) { Ink.wash(); }
                    switch(tone){ case 0: pen.hue(); break; default: break; }
                    for(Ink jar : jars){ jar.hue(); }
                }
            }""")
        self.assertEqual([index.classify(c)[0] for c in calls], ["value","void","value","value"])

    def test_receiver_cannot_fall_back_to_a_shadowed_static_class(self):
        index, calls = _lesson("""
            class Ink { static void wash(){} }
            class Studio {
                void paint(){
                    try { Ink.wash(); } catch (Exception Ink) { Ink.wash(); }
                    Ink.wash();
                }
            }""")
        self.assertEqual([index.classify(c)[0] for c in calls], ["void","unknown","void"])

    def test_unsupported_and_conflicting_calls(self):
        for source in (
            "class Studio { void paint(){ mix(1); } int mix(int x){return x;} void mix(long x){} }",
            "class Studio { void paint(){ mix(1); } void mix(int... xs){} void mix(int x){} }",
            "class Studio { void paint(){ missing(); } }",
            "class Studio { void paint(){ Ink.mark(); } Ink Ink; } class Ink { static void mark(){} }",
            "class Studio { void paint(Ink Ink){ Ink.mark(); } } class Ink { static void mark(){} }",
            "class Studio extends Sheet { void paint(){ Ink.mark(); } }"
            "class Sheet { Ink Ink; } class Ink { static void mark(){} }",
            "class Studio { void paint(){ class Ink {} Ink.mark(); } } class Ink { static void mark(){} }",
            "class Studio { void paint(Ink[] pen){ pen.mark(); } } class Ink { void mark(){} }",
            "class Studio { void paint(Other pen){ pen.mark(); } } class Ink { void mark(){} }",
            "class Studio { void paint(){ new Ink().mark(); } } class Ink { private void mark(){} }",
            "class Studio { static void paint(){ this.mark(); } void mark(){} }",
            "class Studio { void paint(){ Ink.mark(); } } class Ink { void mark(){} }",
            "class Studio { void paint(){ mix(); } void mix(int n){} }",
            "class Studio { void paint(){ super.mix(); } void mix(){} }",
        ):
            with self.subTest(source=source):
                index, calls = _lesson(source)
                shape, evidence, reason = index.classify(calls[0])
                self.assertEqual((shape, evidence), ("unknown", ()))
                self.assertRegex(reason, r"^[a-z-]{1,32}$")

    def test_wrong_method_and_budget(self):
        source = ("class Studio { void mark(){} void draw(){mark();} void paint(){"
                  + "mark();" * 256 + "} }")
        index, calls = _lesson(source)
        self.assertEqual(index.classify(calls[0])[:2], ("unknown", ()))
        for call in calls[1:256]:
            self.assertEqual(index.classify(call)[0], "void")
        self.assertEqual(index.classify(calls[-1]), ("unknown", (), "budget"))
        self.assertEqual(index.classify(calls[1])[0], "void")

    def test_evidence_bound(self):
        methods = "".join("void mark(P%d ink) {} " % i for i in range(17))
        classes = "".join("class P%d {} " % i for i in range(17))
        index, calls = _lesson("class Studio {" + methods + "void paint(P0 p){ mark(p); }}" + classes)
        self.assertEqual(index.classify(calls[0]), ("unknown", (), "evidence-limit"))
