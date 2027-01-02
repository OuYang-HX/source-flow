"""Observe a brush call after an early exit or a local flag update."""

from unittest import TestCase

from jstring import Inspector, Request


FACT = "evaluation_gate"
OPTIONS = dict(inputs="parameters", expected=["input", 0], scope="function")
CALL = "marker(b)"


def drawings():
    yield ("Sheet.py", "def draw(a: bool, b: bool):\n    if not a:\n        return\n    marker(b)\n",
           "def draw(a: bool, b: bool):\n    active = b\n    if a:\n        active = a\n"
           "    if active:\n        marker(b)\n")
    for ext, header, local in (
        ("java", "class Sheet { static void draw(boolean a, boolean b)", "boolean active = b"),
        ("c", "void draw(_Bool a, _Bool b)", "_Bool active = b"),
        ("cpp", "void draw(bool a, bool b)", "bool active = b"),
        ("go", "package art\nfunc draw(a bool, b bool)", "active := b"),
        ("rs", "fn draw(a: bool, b: bool)", "let mut active = b"),
        ("js", "function draw(a, b)", "let active = b"),
        *((ext, "function draw(a: boolean, b: boolean): void", "let active: boolean = b")
          for ext in ("ts", "tsx", "ets")),
    ):
        head = header + " {\n    "
        end = "\n} }\n" if ext == "java" else "\n}\n"
        semi = "" if ext == "go" else ";"
        cond = "if %s" if ext in ("go", "rs") else "if (%s)"
        early = (cond % "!a") + " { return" + semi + " }\n    " + CALL + semi
        update = (local + semi + "\n    " + (cond % "a") + " { active = a" + semi + " }\n    "
                  + (cond % "active") + " { " + CALL + semi + " }")
        yield "Sheet." + ext, head + early + end, head + update + end


class GateFlowLanguages(TestCase):
    def test_call_gate_across_statements(self):
        for path, early, updated in drawings():
            for source, reached, different in ((early, 2, 0), (updated, 3, 1)):
                with self.subTest(path=path, reached=reached):
                    start = source.encode().index(CALL.encode())
                    req = Request(path, start, start + len(CALL), FACT, OPTIONS)
                    fact = Inspector({path: source}).decide(req).answer["facts"][FACT]
                    self.assertEqual(fact["reached"], reached, fact.get("reasons"))
                    self.assertEqual(fact["different"], different)
