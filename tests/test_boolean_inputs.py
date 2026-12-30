"""Input order is part of the answer, even for unused paint switches."""
import json
import unittest
from unittest.mock import patch

from jstring import Inspector, Reason, Request

_PARAMETERS = {"inputs": "parameters"}
_BINARY = {"inputs": "columns", "nulls": "absent"}
_TERNARY = {"inputs": "columns", "nulls": "possible"}
_FACT = "boolean_outcomes"


def _ask(ext, template, expr, contract):
    file = "draw." + ext
    source = template.replace("@", expr)
    start = len(template.split("@")[0].encode())
    return Inspector({file: source}).decide(Request(file, start, start + len(expr.encode()), _FACT, contract))


def _explicit(*names, nullable=False):
    return {"inputs": [{"name": name, "nullable": nullable} for name in names]}


class BooleanInputs(unittest.TestCase):
    def compare(self, ext, template, expr, schema, explicit):
        old, new = (_ask(ext, template, expr, obj) for obj in (explicit, schema))
        for decision in (old, new):
            self.assertEqual(decision.reason, Reason.SOLVED, decision.diagnostics)
        before, after = (d.answer["facts"][_FACT] for d in (old, new))
        for key in ("counts", "witnesses", "essential", "evidence", "verdict"):
            self.assertEqual(before[key], after[key])
        self.assertFalse({"inputCount", "inputOrder", "nulls"}.intersection(before))
        self.assertEqual(after["inputCount"], len(explicit["inputs"]))
        self.assertEqual(after["inputOrder"], schema["inputs"])
        self.assertNotIn("violet", json.dumps(after))
        return after

    def test_parameters(self):
        typed = "function paint(violet:boolean, ink:boolean):boolean { return @; }"
        for ext, template in [
            ("java", "class Dot { static boolean paint(boolean violet, boolean ink) { return @; } }"),
            ("js", "function paint(violet, ink) { return @; }"),
            ("ts", typed), ("tsx", typed), ("ets", typed),
            ("py", "def paint(violet, ink): return @"),
            ("go", "package draw\nfunc paint(violet, ink bool) bool { return @ }"),
            ("c", "_Bool paint(_Bool violet, _Bool ink) { return @; }"),
            ("cpp", "bool paint(bool violet, bool ink) { return @; }"),
            ("rs", "fn paint(violet:bool, ink:bool) -> bool { @ }"),
        ]:
            with self.subTest(ext=ext):
                expr = "not ink" if ext == "py" else "!ink"
                result = self.compare(ext, template, expr, _PARAMETERS, _explicit("violet", "ink"))
                self.assertEqual(result["essential"], [1])
                self.assertEqual(result["witnesses"]["false"], [False, True])
                self.assertNotIn("nulls", result)
                self.assertIn("primitive Boolean", " ".join(result["assumptions"]))

    def test_columns(self):
        for schema in (_BINARY, _TERNARY):
            with self.subTest(schema=schema):
                result = self.compare("sql", "SELECT shade FROM dots AS s WHERE @",
                                      "S.VIOLET OR ink AND s.violet", schema,
                                      _explicit("violet", "ink", nullable=schema == _TERNARY))
                self.assertEqual(result["nulls"], schema["nulls"])
                self.assertEqual([e["index"] for e in result["evidence"]], [0, 1, 0])
                self.assertEqual(result["essential"], [0])
                self.assertEqual(result["counts"]["null"], 3 if schema == _TERNARY else 0)

    def test_shape_and_scope(self):
        template = "def paint(ink): return @"
        for obj in (None, {"inputs": "columns"}, {"inputs": "columns", "nulls": True},
                    {"inputs": "columns", "nulls": "auto"}, {"inputs": "parameters", "nulls": "absent"},
                    {"inputs": "auto"}, {**_BINARY, "extra": 0}):
            self.assertEqual(_ask("py", template, "not ink", obj).reason, Reason.INVALID_INPUT)
        for ext, source, expr, obj in [
            ("py", template, "not ink", _BINARY),
            ("py", "def paint(): return @", "True", _PARAMETERS),
            ("py", "def paint(ink: int): return @", "not ink", _PARAMETERS),
            ("js", "function paint(ink) { return @; }", "!shade", _PARAMETERS),
            ("sql", "SELECT @ FROM dots", "ink", _PARAMETERS),
            ("sql", "SELECT @ FROM dots", "TRUE", _TERNARY),
            ("sql", "SELECT @ FROM dots", "CTID", _BINARY),
            ("sql", "SELECT @ FROM dots AS s", "dots.ink", _BINARY),
        ]:
            with self.subTest(source=source, expr=expr):
                self.assertEqual(_ask(ext, source, expr, obj).reason, Reason.UNSUPPORTED)

    def test_limits(self):
        for size, schema, expected in [(10, _TERNARY, Reason.SOLVED), (11, _TERNARY, Reason.EXHAUSTED),
                                       (16, _BINARY, Reason.SOLVED), (17, _BINARY, Reason.EXHAUSTED)]:
            names = [f"ink{i}" for i in range(size)]
            self.assertEqual(_ask("sql", "SELECT @ FROM dots", " AND ".join(names), schema).reason, expected)
            if size >= 16:
                source = "def paint(" + ", ".join(names) + "): return @"
                self.assertEqual(_ask("py", source, "not ink0", _PARAMETERS).reason, expected)

    def test_unexpected_error(self):
        with patch("jstring.boolean_outcomes.solve", side_effect=ValueError("internal")):
            with self.assertRaisesRegex(ValueError, "internal"):
                _ask("py", "def paint(ink): return @", "not ink", _PARAMETERS)
