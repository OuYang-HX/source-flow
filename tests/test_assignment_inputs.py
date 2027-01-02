"""Count zero-test rows where a drawing pad lacks an explicit assignment."""

from unittest import TestCase

from jstring.review import review
from jstring.review_queue import select
from tests.test_review_contract import record


CALL = "emit(pad)"
FACT = "definite_assignment"
HEADS = {
    "py": "def draw(x, y):",
    "java": "class Page { static void draw(int x, int y) { int pad;",
    "c": "void draw(int x, int y) { int pad;",
    "cpp": "void draw(int x, int y) { int pad;",
    "go": "package art\nfunc draw(x int, y int) {\n    var pad int",
    "rs": "fn draw(x: i32, y: i32) { let mut pad: i32;",
    "js": "function draw(x, y) { let pad;",
    **{ext: "function draw(x: number, y: number): void { let pad: number;"
       for ext in ("ts", "tsx", "ets")},
}


def drawing(ext, steps):
    semi = "" if ext in ("py", "go") else ";"
    lines = [HEADS[ext]]
    for condition, action in steps:
        if not condition:
            lines.append("    " + action + semi)
        elif ext == "py":
            lines.append(f"    if {condition}:\n        {action}")
        else:
            if ext in ("js", "ts", "tsx", "ets"):
                condition = condition.replace("==", "===").replace("!=", "!==")
            if ext not in ("go", "rs"):
                condition = f"({condition})"
            lines.append(f"    if {condition} {{ {action}{semi} }}")
    lines.append("    " + CALL + semi)
    if ext != "py":
        lines.append("} }" if ext == "java" else "}")
    return "\n".join(lines) + "\n"


class AssignmentInputs(TestCase):
    def check(self, ext, steps, expected, counts=None, expect="written"):
        path = "Page." + ext
        source = drawing(ext, steps)
        contract = dict(argument=0, inputs="zero", expect=expect)
        report = review(None, {path: source.encode()}, [record(path, source, CALL)],
                        whole_match=True, facts=FACT, contract=contract)
        fact = report["items"][0]["after"]["facts"][FACT]
        self.assertEqual(fact["comparison"], expected, fact.get("reasons"))
        if counts is not None:
            self.assertEqual((fact["reachedCount"], fact["missingCount"]), counts)
        self.assertEqual(bool(select(report, "definite-assignment")[0]), expected != "absent")

    def test_complementary_guards_require_the_same_input(self):
        for ext in HEADS:
            for other, expected, missing in (("x", "absent", 0), ("y", "present", 1)):
                with self.subTest(ext=ext, other=other):
                    steps = [("x == 0", "pad = 1"), (f"{other} != 0", "pad = 2")]
                    self.check(ext, steps, expected, (4, missing))

    def test_early_return_excludes_only_its_own_rows(self):
        for ext in HEADS:
            with self.subTest(ext=ext):
                prefix = [("x == 0", "return")]
                self.check(ext, prefix + [("x != 0", "pad = y")], "absent", (2, 0))
                self.check(ext, prefix + [("y != 0", "pad = x")], "present", (2, 1))

    def test_declaration_and_unconditional_assignment(self):
        for ext in HEADS:
            with self.subTest(ext=ext):
                if ext != "py":
                    self.check(ext, [], "present", (4, 4))
                self.check(ext, [("", "pad = x")], "absent", (4, 0))

    def test_implicit_initialization_is_not_an_explicit_write(self):
        for ext in ("js", "go"):
            with self.subTest(ext=ext):
                self.check(ext, [], "absent", (4, 0), expect="initialized")
                self.check(ext, [("x == 0", "pad = 3")], "present", (4, 2))

    def test_unreachable_and_unsupported_guards_stay_queued(self):
        self.check("py", [("", "pad = 1"), ("x == 0", "return"), ("x != 0", "return")], "unknown")
        self.check("java", [("visible(x)", "pad = 2")], "unknown")
