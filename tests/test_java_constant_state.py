"""Same-class primitive constant evidence. Only the supplied source is parsed."""
import unittest
from unittest.mock import patch

from jstring import Inspector
from jstring.review import review


def state(source, extra=None):
    before, rest = source.split("«")
    target, after = rest.split("»")
    raw = (before + target + after).encode()
    tool = Inspector({"A.java": raw, **(extra or {})})
    if error := tool.evaluator.source_error("A.java"):
        raise AssertionError(error)
    start = len(before.encode())
    facts = tool.at("A.java", start, start + len(target.encode()), facts="state,value")["facts"]
    return facts["state"]


class JavaConstantStateTests(unittest.TestCase):
    def test_java_line_terminators_end_comments_without_moving_source_offsets(self):
        for eol in (b"\n", b"\r\n", b"\r"):
            raw = (b"class A { static final int N=4; int f(){ // note" + eol
                   + b" int N=7;" + eol + b" return N; } }")
            start = raw.rindex(b"N")
            view = Inspector({"A.java": raw})
            for snapshot in (view, view.updated({"A.java": raw})):
                result = snapshot.at("A.java", start, start + 1, facts="state")
                self.assertEqual(result["facts"]["state"]["value"], 7)
                node = snapshot.evaluator.node_at("A.java", 3, 9)
                self.assertEqual((node.type, node.byte_range), ("identifier", (start, start + 1)))
                self.assertEqual(snapshot.evaluator._data["A.java"], raw)

    def test_same_class_read_and_combined_test_retain_literal_evidence(self):
        raw = ("class Panel extends Parent {\n"
               "  private static final boolean WIDE = false;\n"
               "  static final int MARGIN = 5;\n"
               "  boolean choose() { int m = MARGIN; return «!WIDE && m == 5»; }\n}")
        fact = state(raw)
        self.assertIs(fact["value"], True)
        positions = [step for step in fact["evidence"] if step["role"] == "field"]
        self.assertEqual([r["line"] for r in positions], [2, 3])
        self.assertEqual({step["file"] for step in positions}, {"A.java"})
        source = raw.encode()
        self.assertEqual([source[r["byteOffset"]["start"]:r["byteOffset"]["end"]] for r in positions],
                         [b"false", b"5"])

    def test_do_not_guess_aliases_or_fold_dynamic_and_ambiguous_fields(self):
        for declaration in ["static boolean V=true;", "final boolean V=true;",
                            "static final Boolean V=true;", "static final boolean V=f();",
                            "static final boolean V=other;", "static final boolean V=2<3;",
                            "static final boolean[] V={true};", "static final boolean V[]= {true};",
                            "static final boolean V=true; static final boolean V=false;"]:
            with self.subTest(declaration=declaration):
                reply = state("class A { " + declaration + " Object f(){ return «V»; }}")
                self.assertNotIn("value", reply)
        base = "class A { static final int N=2; int f(){return «N»;} }"
        self.assertNotIn("value", state(base, {"B.java": "class A { static final int N=3; }"}))
        self.assertNotIn("value", state("class A { static final int N=2; "
                                        "class B { int f(){return «N»;} } }"))
        self.assertNotIn("value", state("class A { static final int N=2; "
                                        "int f(B b) {return «b.N»;} }"))

    def test_shadowing_never_becomes_a_field_read(self):
        for code, expected in [("int f(int N){return «N»;}", None),
                               ("int f(){int N=7; return «N»;}", 7),
                               ("boolean f(Object x){if (x instanceof Integer N) return «N == 4»; "
                                "return false;}", None)]:
            fact = state("class A { static final int N=4; " + code + " }")
            self.assertEqual(fact.get("value"), expected, fact)
            self.assertNotIn("field", [p["role"] for p in fact.get("evidence", [])])

    def test_new_snapshot_and_pr_recompute_when_only_field_changes(self):
        old = b"class A { static final int N=3; int f(){return N;} }"
        new = old.replace(b"N=3", b"N=4")
        first = Inspector({"A.java": old})
        later = first.updated({"A.java": new})
        pos = old.rindex(b"N")
        for tool, n in [(first, 3), (later, 4), (first, 3)]:
            result = tool.at("A.java", pos, pos + 1, facts="value,state")["facts"]
            self.assertEqual(result["value"]["value"], n)
            self.assertEqual(result["state"]["value"], n)
        snapshots = {"A.java": old}, {"A.java": new}
        current = review(*snapshots, facts="state", include_values=True)
        with patch("jstring.review_reuse.reuse", return_value=None):
            direct = review(*snapshots, facts="state", include_values=True)
        self.assertEqual(current, direct)
        self.assertEqual(current["items"][0]["after"]["facts"]["state"]["value"], 4)
        self.assertEqual(current["items"][0]["before"]["facts"]["state"]["value"], 3)
