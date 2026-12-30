"""Exercise the public selection and the redacted review handoff."""
import unittest

from jstring import Inspector
from jstring.review import review
from jstring.review_context import _fact_summary


FILE = "Art.java"
PROGRAM = b"""class Paint { int tint(int n) { return 100; } }
class Indigo extends Paint { int tint(int n) { return n+5; } }
class Umber extends Paint { int tint(int n) { return n-2; } }
class Art {
    int color(boolean dark) {
        Paint p = new Indigo();
        int w = 2;
        if (dark) { p = new Umber(); w = 9; }
        return p.tint(w);
    }
}
"""
START = PROGRAM.rindex(b"p.tint(w)")
END = START + len(b"p.tint(w)")
KEY = "correlated_constraints"


class CorrelatedView(unittest.TestCase):
    def test_public_result_and_order(self):
        v = Inspector({FILE: PROGRAM})
        def values():
            return v.at(FILE, START, END, facts=KEY)["facts"][KEY]
        expected = values()
        self.assertTrue(expected["complete"])
        self.assertEqual(expected["values"], [7])
        before = v.at(FILE, START, END, facts="receiver_constraints")["facts"]["receiver_constraints"]
        self.assertFalse(before["complete"])
        scratch = values()
        scratch["values"][0] = -1
        scratch["evidence"][0]["byteOffset"].clear()
        self.assertEqual(values(), expected)
        self.assertEqual(v.at(FILE, START, END, facts="receiver_constraints")["facts"]["receiver_constraints"],
                         before)
        branch = v.updated({FILE: PROGRAM.replace(b"n-2", b"n-1")})
        self.assertEqual(branch.at(FILE, START, END, facts=KEY)["facts"][KEY]["values"], [7, 8])
        self.assertEqual(values(), expected)

    def test_report_and_summary(self):
        capture = dict(text="p.tint(w)", range=dict(byteOffset=dict(start=START, end=END)))
        records = [dict(file=FILE, ruleId="draw", **capture, metaVariables={"single":{"TINT":capture}})]
        def side(verbose):
            reply = review(None, {FILE: PROGRAM}, records, captures="TINT", facts=KEY,
                           include_values=verbose)
            return reply["items"][0]["after"]
        full = side(True)
        self.assertEqual(full["facts"][KEY]["values"], [7])
        redacted = side(False)
        self.assertFalse({"values", "interval"} & set(redacted["facts"][KEY]))
        brief = _fact_summary(redacted)["facts"][KEY]
        self.assertEqual(brief["partitionCount"], 2)
        self.assertFalse(brief["unresolvedCall"])
        self.assertTrue(brief["evidence"])

    def test_spelling_independent_go_groups(self):
        names = ["first", *(f"stroke{i}" for i in range(13)), "next"]
        expr = "first && !next"
        source = "package canvas\nfunc hollow(" + ", ".join(names[:-1]) + " bool, next bool) bool {\n"
        source += " return " + expr + "\n}\n"
        pos = source.index(expr)
        def query(text):
            return Inspector({"ink.go": text}).assess(
                "ink.go", pos, pos+len(expr), fact="boolean_outcomes",
                contract={"inputs":[dict(name=n, nullable=False) for n in names]}
            )["facts"]["boolean_outcomes"]
        outcome = query(source)
        self.assertEqual(outcome["counts"], dict(true=8192, false=24576, null=0))
        self.assertEqual(outcome["essential"], [0, 14])
        decls = [e for e in outcome["evidence"] if e["role"] == "parameter"]
        self.assertEqual([source[e["byteOffset"]["start"]:e["byteOffset"]["end"]] for e in decls], names)
        self.assertFalse(query(source.replace("next bool", "next byte"))["complete"])
