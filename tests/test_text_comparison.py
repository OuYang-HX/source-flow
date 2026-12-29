"""Source-backed comparison checks. The title snippets are never executed."""
import json
import unittest

from evaluation.quality import text_comparison as oracle
from jstring import Inspector
from jstring.dataflow import DataFlow
from jstring.structure import enclosing
from jstring.text_comparison import FullTextContract, describe
from jstring.typed_calls import TypedCalls


def select(text, file="Design.py", view=None):
    before, expression, after = text.split("§")
    if view is None:
        view = Inspector({file: before + expression + after})
    ev = view.evaluator
    node = ev.exact_node(file, len(before.encode()), len((before + expression).encode()))
    unit = view._unit(enclosing(node), ev.language_of(file))
    flow = DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit)
    return flow, file, node, unit


def result(text, file="Design.py"):
    args = select(text, file)
    return describe(*args, contract=FullTextContract(args[1], args[2]))


class TextComparisonTests(unittest.TestCase):
    def assert_unknown(self, fact):
        self.assertEqual((fact["status"], fact["complete"]), ("unknown", False))
        self.assertTrue(fact["reasons"])
        for k in ("match", "fullEqual", "exactEqual", "coverage", "comparison", "left", "right"):
            self.assertIsNone(fact[k])

    def test_frozen_independent_examples(self):
        self.assertEqual(oracle.FROZEN, "3a84d7a2ee57188ed7b3610ad2a20e9efbcdc0f17732a9650b82b1a52a5a2777")
        self.assertEqual(len(oracle.frozen()), 128)
        self.assertEqual(oracle.measure()["totals"], {"matched": 99, "protected": 29})

    def test_observation_and_contract_are_separate(self):
        args = select('def show():\n    return §"violet".startswith("vio")§')
        fact = describe(*args)
        self.assertEqual((fact["coverage"], fact["match"], fact["fullEqual"]), ("partial", True, False))
        self.assertIsNone(fact["comparison"])
        self.assertNotIn("violet", json.dumps(fact))
        checked = describe(*args, contract=FullTextContract(args[1], args[2]))
        self.assertEqual(checked["comparison"]["status"], "partial-match")
        checked["left"]["source"]["byteOffset"].clear()
        self.assertEqual(describe(*args), fact)

    def test_contract_anchor_and_updated_snapshot(self):
        old = 'def show():\n    return §"draw".endswith("aw")§'
        new = old.replace("draw", "drop")
        original = Inspector({"Design.py": old.replace("§", "")})
        updated = original.updated({"Design.py": new.replace("§", "")})
        before, after = select(old, view=original), select(new, view=updated)
        doc = FullTextContract(before[1], before[2])
        self.assert_unknown(describe(*after, contract=doc))
        self.assert_unknown(describe(after[0], *before[1:]))
        self.assert_unknown(describe(*before, contract=FullTextContract("Else.py", before[2])))
        self.assert_unknown(describe(*before, contract=FullTextContract(before[1], before[2].parent)))
        self.assert_unknown(describe(*before, contract=True))
        self.assertTrue(describe(*before, contract=doc)["match"])
        self.assertFalse(describe(*after)["match"])

    def test_complete_slice_and_unsuccessful_prefix(self):
        for expression, coverage, match in (
            ('"cut"[-6:9:1] == "cut"', "full", True),
            ('"cup".startswith("ce")', "partial", False),
            ('"q".startswith("qt")', "full", False),
            ('"line"[1:3] == "line"[1:3]', "partial", True),
        ):
            value = result("def show():\n    return §" + expression + "§")
            self.assertEqual((value["coverage"], value["match"]), (coverage, match))
            self.assertEqual(value["comparison"]["status"], "agrees")
        partial = result('def show():\n    return §"plate"[1:3:1] == "la"§')
        self.assertEqual(partial["comparison"]["status"], "partial-match")
        self.assert_unknown(result('def show():\n    return §"plate"[:2,] == "pl"§'))

    def test_distinct_native_units_and_subunits(self):
        py = result('def show():\n    return §"🚀"[:1] == "🚁"[:1]§')
        java = result('class C { boolean f(){ return §"🚀".substring(0,1).equals("🚁".substring(0,1))§; }}',
                      "C.java")
        go = result('package art\nfunc f() bool { return §"🚀"[:1] == "🚁"[:1]§ }', "art.go")
        self.assertEqual([r["left"]["length"] for r in (py, java, go)], [1, 2, 4])
        self.assertEqual([r["match"] for r in (py, java, go)], [False, True, True])
        self.assertTrue(all(r["left"]["end"] == 1 for r in (py, java, go)))

    def test_case_policy_is_orthogonal_to_coverage(self):
        folded = result('class C { boolean f(){ return §"Mint".regionMatches(true,0,"minT",0,2)§; }}',
                        "C.java")
        self.assertEqual((folded["match"], folded["fullEqual"], folded["exactEqual"]), (True, True, False))
        self.assertEqual(folded["comparison"]["status"], "agrees")
        self.assert_unknown(result('def show():\n    return §"ß".upper() == "ss".upper()§'))
        self.assert_unknown(result('def show():\n    return §"blue".upper() == "BLUE"§'))

    def test_copied_ranges_and_length_expressions(self):
        value = result('def draw():\n    base = "tiles"\n    atom = base[1:]\n'
                       '    return §atom[:len(atom)-1] == "ile"§')
        self.assertEqual((value["left"]["length"], value["left"]["start"], value["left"]["end"]),
                         (5, 1, 4))
        self.assertEqual(value["left"]["source"]["line"], 2)
        self.assertEqual(value["left"]["line"], 4)
        self.assert_unknown(result('def draw(len):\n    return §"tiles"[:len("ti")] == "ti"§'))
        self.assert_unknown(result('def draw(flag):\n    base = "tiles"\n    if flag: base = "grid"\n'
                                   '    return §base[:2] == "ti"§'))

    def test_go_package_binding_and_index_width(self):
        narrow = ('package art\nfunc draw() bool { word := "' + "p" * 256 +
                  '"; var n uint8 = 255; return §word[:n+1] == ""§ }')
        self.assert_unknown(result(narrow, "art.go"))
        self.assert_unknown(result(narrow.replace("return", "k := n; return").replace("n+1", "k+1"),
                                   "art.go"))
        self.assertEqual(result(narrow.replace("uint8", "int"), "art.go")["coverage"], "full")
        shadow = ('package art\nimport mark "strings"\nvar check = mark.HasPrefix\n'
                  'func draw(mark interface { HasPrefix(string, string) bool }) bool '
                  '{ return §mark.HasPrefix("ring", "ri")§ }')
        self.assert_unknown(result(shadow, "art.go"))
        standard = ('package art\nimport ( word "strings" )\n'
                    'func draw() bool { return §word.HasPrefix("ring", "ri")§ }')
        self.assertEqual(result(standard, "art.go")["comparison"]["status"], "partial-match")
        self.assert_unknown(result(standard.replace('"strings"', '"example.test/word"'), "art.go"))

    def test_go_type_parameters_can_hide_the_import(self):
        head = 'package art\nimport "strings"\nvar show = strings.HasPrefix\n'
        constraint = "interface{ ~string; HasPrefix(string) bool }"
        body = '() bool {return §strings.HasPrefix("mark", "m")§}'
        generic = head + "func draw[strings " + constraint + "]" + body
        receiver = (head + "type Frame[T " + constraint + "] int\n"
                    "func (f Frame[strings]) draw" + body)
        self.assert_unknown(result(generic, "art.go"))
        self.assert_unknown(result(receiver, "art.go"))

    def test_budgets_and_unconfirmed_syntax(self):
        combined = '"' + "t" * 180 + '" + "' + "r" * 80 + '"'
        deep = "(" * 20 + '"note"' + ")" * 20
        for operand in (combined, deep, '"grid"[::2]', 'b"note"', '"grid".strip()'):
            self.assert_unknown(result("def draw():\n    return §" + operand + ' == "note"§'))
        self.assert_unknown(result('# coding: latin-1\ndef draw():\n    return §"é".endswith("é")§'))
        escaped = r'class C { boolean f(){ return "a\u0062".equals("ab"); }}'
        view = Inspector({"C.java": escaped})
        ev = view.evaluator
        self.assertIn("Unicode escape", ev.source_error("C.java"))
        self.assertIsNone(ev.root_of("C.java"))
        flow = DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit)
        self.assert_unknown(describe(flow, "C.java", None, None))
