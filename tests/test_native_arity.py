"""Source-only native count contracts. No sample is compiled or invoked."""
import unittest

from jstring import Inspector
from jstring.arity import describe
from jstring.direct_calls import Unresolved
from tests.test_arity import _fact, _select


class NativeArityTests(unittest.TestCase):
    def unknown(self, row):
        self.assertFalse(row["complete"], row)
        self.assertTrue(row["reasons"])
        self.assertEqual((row["comparison"], row["contract"]), ("unknown", "unknown"))
        self.assertEqual((row["issues"], row["evidence"]), ([], []))

    def test_written_counts_and_evidence(self):
        for file in ("unit.c", "unit.cpp"):
            for args, comparison, issues in (
                ("n", "fewer", ["missingRequired"]),
                ("n, 2", "equal", []),
                ("n, 2, 3", "more", ["tooManyPositional"]),
            ):
                call = f"point({args})"
                source = "static void point(int x, int y) {} void draw(int n) {" + call + ";}"
                row = _fact(file, source, call)
                self.assertTrue(row["complete"], row)
                self.assertEqual((row["mode"], row["comparison"]), ("static", comparison))
                self.assertEqual(row["contract"], "incompatible" if issues else "compatible")
                self.assertEqual(row["issues"], issues)
                self.assertEqual([row[k] for k in ("parameters", "minArgs", "maxArgs", "maxPositional")], [2]*4)
                sites = {s["role"]: source[s["byteOffset"]["start"]:s["byteOffset"]["end"]]
                         for s in row["evidence"]}
                self.assertEqual(sites, dict(call=call, arguments=f"({args})", declaration="point",
                                             parameters="(int x, int y)"))

    def test_zero_and_boolean(self):
        source = "void reset() {} void draw(void) {reset();}"
        self.unknown(_fact("unit.c", source, "reset()"))
        self.assertEqual(_fact("unit.cpp", source, "reset()")["parameters"], 0)
        self.assertEqual(_fact("unit.c", source.replace("reset()", "reset(void)", 1), "reset()")["parameters"], 0)
        row = _fact("unit.cpp", "bool invert(bool b){return !b;} bool run(){return invert(true);}", "invert(true)")
        self.assertEqual(row["comparison"], "equal")

    def test_unknown_declarations_and_operands(self):
        head = "void dot(int x) {} "
        caller = "void run(void) {dot(1);}"
        for source in (
            "void dot(int x); " + head + caller,
            head + "void dot() {} " + caller,
            caller + head,
            "void dot(int x=0) {} " + caller,
            "void dot(int x, ...) {} " + caller,
            "void dot(int &x) {} " + caller,
            "void dot(int *x) {} " + caller,
            "#define N 1\n" + head + caller,
            head + "void run(int dot) {dot(1);}",
            head + "void run() {int dot=0; dot(1);}",
        ):
            self.unknown(_fact("unit.cpp", source, "dot(1)"))
        for expr in ("(dot)(1)", "dot(xs...)", "dot(other())", "dot(++n)"):
            self.unknown(_fact("unit.cpp", head + "void run(int n) {" + expr + ";}", expr))

    def test_budget_and_resolution_are_independent(self):
        file = "unit.c"
        source = "void dot(int x) {} void run(void) {dot();}"
        view = Inspector({file: source})
        args = _select(view, file, "dot()")
        self.assertEqual(describe(*args)["comparison"], "fewer")
        with self.assertRaisesRegex(Unresolved, "argument count mismatch"):
            args[0].resolve(file, args[2])
        limited = _select(view, file, "dot()", max_nodes=0)
        for _ in range(2):
            row = describe(*limited)
            self.unknown(row)
            self.assertEqual(row["reasons"], ["direct call index limit exceeded"])
        self.unknown(_fact(file, source + "/*" + " " * 262144 + "*/", "dot()"))
