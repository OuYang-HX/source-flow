"""Post-prediction Juliet labels on tiny, unexecuted Java templates."""
from dataclasses import replace
import unittest

from tree_sitter import Parser

from evaluation.cwe.scenarios import family, scenario_groups, variant
from evaluation.cwe.suite import Member, SuiteCase
from jstring.languages import grammar


def fixture(*members):
    parser = Parser(grammar("java"))
    cwe = int(members[0][0].partition("_")[0][3:])
    case = SuiteCase(1, cwe, tuple(Member("Java/src/testcases/" + name, ()) for name, _ in members))
    roots = tuple(parser.parse(source).root_node for _, source in members)
    return case, roots


class ScenarioTests(unittest.TestCase):
    def test_concrete_entries_and_same_file_helpers(self):
        source = """package demo;
        class Example {
            // 中文前缀, bad() {}
            void badSource() {}
            void bad() {}
            void good() { good1(); good2(); }
            void good1() {}
            void good2() {}
            void goodG2B1(int param) {}
            void goodG2B1Sink(int param) {}
            void goodB2G2() {}
            void goodG2BSink() {}
            void unrelated() {}
            void main() {}
            class Nested { void bad() {} void goodB2G() {} }
        }""".encode()
        case, roots = fixture(("CWE369_Divide_by_Zero__int_zero_modulo_21.java", source))
        self.assertEqual(variant(case), "21")
        self.assertEqual(family(case), "int_zero_modulo")
        expected = {
            "bad": ((0, source.index(b"void badSource")), (0, source.index(b"void bad()"))),
            "good1": ((0, source.index(b"void good1")),),
            "good2": ((0, source.index(b"void good2")),),
            "goodG2B1": ((0, source.index(b"void goodG2B1(")), (0, source.index(b"void goodG2B1Sink"))),
            "goodB2G2": ((0, source.index(b"void goodB2G2")),),
        }
        self.assertEqual(scenario_groups(case, roots), expected)
        relabeled = replace(case, files=(replace(case.files[0], lines=(1, 100)),))
        self.assertEqual(scenario_groups(relabeled, roots), expected)

    def test_underscored_helpers_and_numbered_entries(self):
        source = b"""package p;
        class Example {
            void bad() {}
            void bad_source() {}
            void goodG2B1_source() {}
            void goodG2B1() {}
            void goodG2B2() {}
            void goodG2B2_sink() {}
            void good3() {}
            void good4() {}
            void good5() {}
        }"""
        case, roots = fixture(("CWE369_Toy__int_random_divide_21.java", source))
        self.assertEqual(scenario_groups(case, roots), {
            "bad": ((0, source.index(b"void bad()")), (0, source.index(b"void bad_source"))),
            "goodG2B1": ((0, source.index(b"void goodG2B1_source")), (0, source.index(b"void goodG2B1()"))),
            "goodG2B2": ((0, source.index(b"void goodG2B2()")), (0, source.index(b"void goodG2B2_sink"))),
            "good3": ((0, source.index(b"void good3")),),
            "good4": ((0, source.index(b"void good4")),),
            "good5": ((0, source.index(b"void good5")),),
        })

    def test_forwarders_in_manifest_order_and_orphan_helpers(self):
        base = "CWE129_Array_Index__int_array_size_53"
        middle = b"package p; class Mid { void bad(int n) {} void goodB2G(int n) {} }"
        main = b"package p; class Main { void bad() {} void goodB2G() {} void good() {} }"
        end = b"package p; class End { void badSink() {} void goodB2GSource() {} void goodG2B() {} }"
        case, roots = fixture((base + "b.java", middle), (base + "a.java", main), (base + "c.java", end))
        self.assertEqual((family(case), variant(case)), ("int_array_size", "53"))
        self.assertEqual(scenario_groups(case, roots), {
            "bad": ((0, middle.index(b"void bad")), (1, main.index(b"void bad")), (2, end.index(b"void badSink"))),
            "goodB2G": ((0, middle.index(b"void goodB2G")), (1, main.index(b"void goodB2G")),
                        (2, end.index(b"void goodB2GSource"))),
        })
        with self.assertRaisesRegex(ValueError, "one Java root"):
            scenario_groups(case, roots[:1])

    def test_variant_81_dispatched_action_belongs_only_to_its_entry(self):
        base = "CWE369_Toy__int_random_divide_81"
        main = b"package p; class Main { void bad() {} void goodB2G() {} void goodG2B() {} }"
        impl = b"package p; class Impl { void action() {} void helper() {} }"
        case, roots = fixture(
            (base + "_bad.java", impl), (base + "_base.java", impl),
            (base + "a.java", main), (base + "_goodG2B.java", impl), (base + "_goodB2G.java", impl),
        )
        self.assertEqual((family(case), variant(case)), ("int_random_divide", "81"))
        action = impl.index(b"void action")
        self.assertEqual(scenario_groups(case, roots), {
            "bad": ((0, action), (2, main.index(b"void bad"))),
            "goodB2G": ((2, main.index(b"void goodB2G")), (4, action)),
            "goodG2B": ((2, main.index(b"void goodG2B")), (3, action)),
        })

    def test_one_sided_and_unknown_templates(self):
        name = "CWE369_Toy__int_random_divide_01.java"
        for method in ("bad", "good1", "goodG2B", "goodB2G"):
            source = f"package p; class X {{ void {method}() {{}} }}".encode()
            case, roots = fixture((name, source))
            self.assertEqual(scenario_groups(case, roots), {method: ((0, source.index(b"void")),)})
        wrapper = b"package p; class X { void good() {} void badSink() {} void good1Source() {} }"
        self.assertEqual(scenario_groups(*fixture((name, wrapper))), {})
        overloaded = b"package p; class X { void bad() {} void bad(int n) {} }"
        self.assertEqual(scenario_groups(*fixture((name, overloaded))), {})
        source = b"package p; class X { void bad() {} void good1() {} }"
        case, roots = fixture(("CWE369_Toy__unknown.java", source))
        self.assertEqual((family(case), variant(case), scenario_groups(case, roots)), ("", "", {}))
        self.assertEqual(scenario_groups(*fixture((name.replace("_01.", "_52b."), source))), {})
        case, roots = fixture((name.replace(".java", "_bad.java"), source),
                              (name.replace(".java", "_good1.java"), source))
        self.assertEqual((family(case), variant(case)), ("int_random_divide", "01"))
        self.assertEqual(scenario_groups(case, roots), {})
