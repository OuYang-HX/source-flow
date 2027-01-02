"""Compare ribbon keys within a Boolean row, ignoring the color arguments."""

from unittest import TestCase

from jstring import Inspector, Request


FACT = "argument_uniqueness"
OPTIONS = dict(model="text", inputs="booleans", arity=4, positions=[0, 2])
CALL = 'ribbon(first,"red",second,"blue")'


def drawings(day_key):
    # At night the keys are blue and red. By day only the second key varies by case.
    yield "Sheet.py", (
        'def paint(day):\n    first = "blue"\n    second = "red"\n'
        f'    if day:\n        first = "red"\n        second = "{day_key}"\n    {CALL}\n')
    yield "sheet.go", (
        'package art\nfunc paint(day bool) {\n    var first string = "blue"\n'
        '    var second string = "red"\n    if day {\n        first = "red"\n'
        f'        second = "{day_key}"\n    }}\n    {CALL}\n}}\n')
    yield "src/lib.rs", (
        'fn paint(day: bool) {\n    let first: &str = if day { "red" } else { "blue" };\n'
        f'    let second: &str = if day {{ "{day_key}" }} else {{ "red" }};\n    {CALL};\n}}\n')
    for ext, head, decl in (
        ("java", "class Sheet { static void paint(boolean day)", "String {}"),
        ("c", "void paint(_Bool day)", "const char *{}"),
        ("cpp", "void paint(bool day)", "const char *{}"),
        ("js", "function paint(day)", "const {}"),
        *((ext, "function paint(day: boolean): void", "const {}: string")
          for ext in ("ts", "tsx", "ets")),
    ):
        end = "} }" if ext == "java" else "}"
        yield "Sheet." + ext, (
            head + " {\n    " + decl.format("first") + ' = day ? "red" : "blue";\n    '
            + decl.format("second") + f' = day ? "{day_key}" : "red";\n    {CALL};\n' + end)


class TextKeysLanguages(TestCase):
    def test_same_possible_keys_do_not_imply_a_collision(self):
        for day_key, comparison, collisions in (("blue", "absent", 0), ("red", "present", 1)):
            for path, source in drawings(day_key):
                with self.subTest(path=path, day_key=day_key):
                    start = source.encode().index(CALL.encode())
                    req = Request(path, start, start + len(CALL), FACT, OPTIONS)
                    fact = Inspector({path: source}).decide(req).answer["facts"][FACT]
                    self.assertEqual(fact["comparison"], comparison, fact.get("reasons"))
                    self.assertEqual(fact["collisions"], collisions)
