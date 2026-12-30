"""Caller-scoped design tables over ordinary drawing modules, as text only."""
import unittest
from unittest.mock import patch

from jstring import Inspector
from jstring.architecture import Architecture
from jstring.callers import Callers
from tests.test_architecture import _at, _document

DRAW = "def draw(x): return line(x) + shade(x) + shade(2)"
EXTRA = "def title(x): return trim(x)"
A = "def edge(n): return n+1"
B = "def shade(n): return n+3"
C = "def trim(n): return n-1"


def fixture(draw=DRAW, documented=(A, B)):
    files = {"art.py": f"from brush import edge as line, shade, trim\n{draw}\n{EXTRA}\n",
             "brush.py": f"{A}\n{B}\n{C}\n"}
    scope = Architecture(Inspector(files))
    doc = _document(scope, "documented-calls", caller=_at(files, "art.py", draw),
                    documented=[_at(files, "brush.py", f) for f in documented])
    return scope, doc


class DocumentedCalls(unittest.TestCase):
    def test_caller_scope_and_repeated_target(self):
        scope, doc = fixture(documented=(A,))
        result = scope.describe(doc)
        self.assertEqual(result["status"], "deviation")
        self.assertTrue(result["complete"])
        self.assertEqual(result["observed"], 1)
        self.assertEqual([site["role"] for site in result["sites"]],
                         ["documented", "undocumented", "undocumented"])
        self.assertEqual(result["sites"][1]["target"], result["sites"][2]["target"])
        self.assertNotEqual(result["sites"][1]["byteOffset"], result["sites"][2]["byteOffset"])
        self.assertEqual(scope.describe(_document(scope, "dependencies", source="art.py",
                                                  allowed=["brush.py"]))["status"], "conforms")

    def test_listed_but_unused_is_not_a_violation(self):
        scope, doc = fixture(documented=(B, C, A))
        result = scope.describe(doc)
        self.assertEqual(result["status"], "conforms")
        self.assertEqual(result["observed"], 0)
        self.assertEqual([d["role"] for d in result["definitions"]],
                         ["caller", "observed", "observed", "unobserved"])

    def test_uncertain_and_partial_evidence(self):
        for targets, expected, count in [((A, B), "unknown", None), ((B,), "deviation", 1)]:
            scope, doc = fixture("def draw(x): return line(x) + other(x)", targets)
            result = scope.describe(doc)
            self.assertEqual(result["status"], expected)
            self.assertEqual(result["observed"], count)
            self.assertFalse(result["complete"])
            self.assertEqual(result["definitions"][-1]["role"], "uncertain")
            self.assertEqual(result["sites"][-1]["role"], "unresolved")

    def test_java_local_and_named_module(self):
        draw = "public static int draw(int n){return edge(n)+Pen.edge(n);}"
        local = "static int edge(int n){return n+2;}"
        files = {"Leaf.java": "public class Leaf {" + draw + local + "}",
                 "Pen.java": "public class Pen { public static int edge(int n){return n-1;} }"}
        scope = Architecture(Inspector(files))
        doc = _document(scope, "documented-calls", caller=_at(files, "Leaf.java", draw),
                        documented=[_at(files, "Leaf.java", local)])
        first = scope.describe(doc)
        self.assertEqual((first["status"], first["observed"]), ("deviation", 1))
        self.assertEqual([site["target"]["file"] for site in first["sites"]], ["Leaf.java", "Pen.java"])

    def test_empty_table_and_no_calls(self):
        review, spec = fixture("def draw(x): return x", ())
        result = review.describe(spec)
        self.assertEqual((result["status"], result["sites"], result["observed"]), ("conforms", [], 0))

    def test_snapshot_and_contract_shape(self):
        scope, doc = fixture()
        other, _ = fixture(DRAW.replace("2", "3"))
        for change in ({"snapshot": other.snapshot}, {"documented": doc["documented"] * 2},
                       {"caller": ["art.py", 0, True]}, {"documented": None},
                       {"documented": [["brush.py", 0, 1]]}, {"role": "callee"}):
            answer = scope.describe(dict(doc, **change))
            self.assertEqual(answer["status"], "unknown")
            self.assertEqual((answer["sites"], answer["definitions"]), ([], []))

    def test_no_result_or_index_aliases(self):
        scope, doc = fixture()
        first = scope.describe(doc)
        first["definitions"][0]["byteOffset"].clear()
        first["sites"][0]["target"].clear()
        first["modules"].clear()
        with patch.object(Callers, "_build", side_effect=AssertionError("rebuilt call index")):
            second = scope.describe(doc)
        self.assertEqual(second["sites"][0]["target"]["file"], "brush.py")
        self.assertEqual(second["definitions"][0]["byteOffset"]["start"], doc["caller"][1])
        self.assertEqual(len(second["modules"]), 2)
