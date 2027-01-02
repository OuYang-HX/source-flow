"""Optional brush choices in ordinary drawing functions."""

from unittest import TestCase

from jstring import Inspector, Request


FACT = "optional_value"
OPTIONS = dict(provider="pick", argument=0)
CALL = "emit(a)"


def drawings():
    yield "Page.py", "def paint():\n    a = pick()\n    ", "if a is None:\n        return\n    ", CALL
    yield "page.go", "package art\nfunc paint() {\n    a := pick()\n    ", "if a == nil { return }\n    ", CALL + "\n}\n"
    yield "src/lib.rs", "fn paint() { let a: Option<i32> = pick(); ", "if a.is_none() { return; } ", CALL + "; }"
    for ext, head, decl, test in (
        ("java", "class Page { static void paint()", "Object a", "a == null"),
        ("c", "void paint(void)", "int *a", "a == 0"),
        ("cpp", "void paint()", "int *a", "a == nullptr"),
        ("js", "function paint()", "let a", "a === null"),
        *((ext, "function paint(): void", "let a: number | null", "a === null")
          for ext in ("ts", "tsx", "ets")),
    ):
        prefix = head + " { " + decl + " = pick(); "
        suffix = CALL + ("; } }" if ext == "java" else "; }")
        yield "Page." + ext, prefix, f"if ({test}) {{ return; }} ", suffix


class OptionalValueSyntax(TestCase):
    def check(self, source, comparison, counts=None, path="Page.py"):
        start = source.encode().index(CALL.encode())
        req = Request(path, start, start + len(CALL), FACT, OPTIONS)
        fact = Inspector({path: source}).decide(req).answer["facts"][FACT]
        self.assertEqual(fact["comparison"], comparison, fact.get("reasons"))
        if counts is not None:
            self.assertEqual((fact["reachedCount"], fact["missingCount"]), counts)

    def test_single_choice_with_and_without_an_early_exit(self):
        for path, head, guard, tail in drawings():
            with self.subTest(path=path, guarded=False):
                self.check(head + tail, "present", (2, 1), path)
            with self.subTest(path=path, guarded=True):
                self.check(head + guard + tail, "absent", (1, 0), path)

    def test_independent_choices_and_rebinding_an_alias(self):
        source = """def paint():
    a = pick()
    brush = a
    other = pick()
    if brush is None:
        return
    a = other
    emit(a)
"""
        self.check(source, "present", (2, 1))
        self.check(source.replace("a = other", "brush = other"), "absent", (2, 0))

    def test_reversed_null_check_and_boolean_combinations(self):
        for op, expected, counts in (("&&", "absent", (1, 0)), ("||", "present", (3, 1))):
            with self.subTest(op=op):
                source = f"""class Page {{
    static void paint() {{
        Object a = pick();
        Object b = pick();
        if (null != a {op} b != null) {{
            emit(a);
        }}
    }}
}}"""
                self.check(source, expected, counts, "Page.java")

    def test_only_missing_or_unreachable(self):
        source = """def paint():
    a = pick()
    if a is not None:
        return
    emit(a)
"""
        self.check(source, "present", (1, 1))
        self.check(source.replace(CALL, "if a is None:\n        return\n    " + CALL), "unknown")

    def test_eight_independent_choices_and_one_over_limit(self):
        for names, expected in (("abcdefgh", "absent"), ("abcdefghi", "unknown")):
            with self.subTest(count=len(names)):
                lines = [f"{name} = pick()" for name in names]
                lines.extend(f"if {name} is None:\n        return" for name in names)
                source = "def paint():\n    " + "\n    ".join([*lines, CALL]) + "\n"
                self.check(source, expected, (1, 0) if expected == "absent" else None)

    def test_unmodeled_brush_source(self):
        self.check("def paint():\n    a = blend()\n    emit(a)\n", "unknown")
