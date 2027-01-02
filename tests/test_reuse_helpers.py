"""Keep each by-value invocation isolated, including during PR replay."""
from copy import deepcopy
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review_queue import select
from jstring.shape_schema import digest
from tests.test_range_java_links import compare, PATH
from tests.test_range_python_links import observe, HUE
from tests.test_reuse_helpers_languages import FACT, OPTIONS


TERM = "y + x"
HELPER = "tones/Hue.java"
FILES = {
    PATH: """package art;
import tones.Hue;
class Panel {
    static int draw(int x, int y) {
        int old = Hue.mix(y,x);
        return old * (y + x);
    }
}""",
    HELPER: """package tones;
public class Hue {
    public static int mix(int a, int b) {
        int tone = blend(b,a);
        return tone;
    }
    private static int blend(int a, int b) { return a - b; }
}"""
}


def files(op):
    return {**FILES, HELPER: FILES[HELPER].replace("a - b", "a " + op + " b")}


def run(snapshot):
    start = snapshot[PATH].index(TERM)
    query = Request(PATH, start, start + len(TERM), FACT, OPTIONS)
    return Inspector(snapshot).decide(query).answer["facts"][FACT]


def pair(op1, op2):
    return compare(files(op1), files(op2), TERM, OPTIONS, FACT)


class ReuseHelpers(TestCase):
    def test_nested_static_calls_and_a_local(self):
        f = run(files("+"))
        self.assertEqual(f["comparison"], "present", f.get("reasons"))
        outer, inner = f["calls"]
        self.assertIsNone(outer["parent"])
        self.assertEqual(len(outer["writes"]), 1)
        self.assertEqual(inner["parent"], 0)
        self.assertEqual((outer["site"]["file"], inner["site"]["file"]), (PATH, HELPER))
        self.assertEqual(inner["returned"]["file"], HELPER)

    def test_only_a_dependency_changes(self):
        self.assertFalse(select(pair("-", "-"), "expression-reuse")[0])
        for a, b in (("+", "-"), ("-", "+"), ("+", "+")):
            self.assertTrue(select(pair(a, b), "expression-reuse")[0])

    def test_pr_rechecks_parentage_and_each_reference(self):
        original = pair("-", "-")
        for change in ("discard", "extra", "detached", "parameters", "before"):
            with self.subTest(change=change):
                report = deepcopy(original)
                f = report["items"][0]["after"]["facts"][FACT]
                outer, inner = f["calls"]
                if change == "discard":
                    f["calls"].pop()
                elif change == "extra":
                    f["calls"].append(deepcopy(inner))
                elif change == "detached":
                    inner["parent"] = None
                elif change == "parameters":
                    inner["parameters"].reverse()
                else:
                    outer["writes"][0]["target"] = deepcopy(inner["target"])
                f["evidenceTag"] = digest({k:v for k,v in f.items() if k != "evidenceTag"})
                self.assertTrue(select(report, "expression-reuse")[0])

    def test_repeated_imported_calls_bind_each_actual_and_its_original_value(self):
        hue = "def shift(t):\n    u = t + 1\n    return u\n"
        source = """from hue import shift as lift
def paint(x,y):
    old = lift(x)
    x = y
    return old + lift(x)
"""
        for replacement, expected in (("x = y", "absent"), ("y = x", "present")):
            f = observe(source.replace("x = y", replacement), {HUE: hue}, "lift(x)", FACT, OPTIONS)
            self.assertEqual(f["comparison"], expected, f.get("reasons"))
            self.assertEqual(len(f["calls"]), 2)

    def test_nested_actual_is_evaluated_in_the_caller(self):
        source = """from hue import shift
def paint(x):
    old = shift(shift(x))
    return old + ((x+1)+1)
"""
        f = observe(source, {HUE: "def shift(t):\n    return t+1\n"}, "(x+1)+1", FACT, OPTIONS)
        self.assertEqual(f["comparison"], "present", f.get("reasons"))
        self.assertEqual([c["parent"] for c in f["calls"]], [None, None])

    def test_unavailable_recursion_effects_and_early_returns(self):
        self.assertEqual(run({PATH: FILES[PATH]})["comparison"], "unknown")
        for code in ("return mix(a,b);", "if (a > 0) return a; return b;",
                     "render(a); return a + b;", "return a / b;", "return a + outside;"):
            with self.subTest(code=code):
                changed = FILES[HELPER].replace("return a - b;", code)
                self.assertEqual(run({**FILES, HELPER:changed})["comparison"], "unknown")
