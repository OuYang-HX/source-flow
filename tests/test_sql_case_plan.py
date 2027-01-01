"""Parse inert PostgreSQL drawing projections without a database."""

from types import SimpleNamespace
from unittest import TestCase

from jstring.decision_errors import Exhausted, Unsupported
from jstring.engine import Evaluator
from jstring.sql_case_plan import extract


_FILE = "Sketch.sql"
_BASE = "CASE WHEN lit THEN 'gold' ELSE 'ink' END"


def _args(source, selection):
    ev = Evaluator({_FILE: source})
    root = ev.root_of(_FILE)
    data = source.encode()
    start = data.index(selection.encode())
    node = ev.exact_node(_FILE, start, start + len(selection.encode()))
    return SimpleNamespace(ev=ev), _FILE, node, SimpleNamespace(node=root, lang="sql")


def _project(expr):
    return extract(*_args(f"SELECT {expr} FROM canvas;", expr))


class SqlCasePlanTest(TestCase):
    def test_nested_first_uses_and_notes(self):
        nested = "CASE WHEN p.wet THEN '墨' ELSE '画''纸' END"
        expr = f"CASE WHEN p.Lit THEN {nested} WHEN wet OR faded THEN '' ELSE '干' END"
        tree, declarations, notes = extract(*_args(f"SELECT {expr} AS hue FROM canvas AS p;", expr))
        self.assertEqual([n.text for n in declarations], [b"Lit", b"wet", b"faded"])
        self.assertTrue(all(n.type == "identifier" for n in declarations))
        self.assertEqual(tree, ("case", (
            (("input", 0), ("case", ((("input", 1), ("text", "墨")),), ("text", "画'纸"))),
            (("or", ("input", 1), ("input", 2)), ("text", "")),
        ), ("text", "干")))
        self.assertEqual([(kind, n.text.decode()) for kind, n in notes], [
            ("condition", "p.Lit"), ("condition", "p.wet"), ("text literal", "'墨'"),
            ("text literal", "'画''纸'"), ("condition", "wet OR faded"),
            ("text literal", "''"), ("text literal", "'干'"),
        ])
        self.assertEqual(declarations[1].end_byte, notes[1][1].end_byte)

    def test_formula_precedence_and_else_binding(self):
        expr = ("CASE WHEN NOT lit OR wet AND lit THEN 'amber' "
                "ELSE CASE WHEN faded THEN 'grey' ELSE 'rose' END END")
        tree, declarations, _ = _project(expr)
        self.assertEqual(tree[1][0][0], ("or", ("not", ("input", 0)),
                                         ("and", ("input", 1), ("input", 0))))
        self.assertEqual(tree[2][1][0][0], ("input", 2))
        self.assertEqual(tuple(n.text for n in declarations), (b"lit", b"wet", b"faded"))

    def test_constant_guard_needs_an_input_somewhere(self):
        tree, names, _ = _project("CASE WHEN false THEN 'sky' WHEN lit THEN 'sun' ELSE 'lake' END")
        self.assertEqual(tree[1][0][0], ("constant", False))
        self.assertEqual(len(names), 1)
        self.assertRaises(Unsupported, _project, _BASE.replace("lit", "true"))

    def test_full_projection_and_snapshot(self):
        for source in (
            f"SELECT {_BASE}, lit FROM canvas",
            f"SELECT {_BASE} FROM canvas WHERE lit",
            f"SELECT {_BASE} FROM (SELECT lit FROM canvas) AS p",
            f"SELECT {_BASE} FROM canvas JOIN frame ON lit",
            f"SELECT CASE WHEN wet THEN {_BASE} ELSE 'red' END FROM canvas",
            f"SELECT {_BASE} FROM canvas; SELECT lit FROM canvas;",
        ):
            with self.subTest(source=source):
                self.assertRaises(Unsupported, extract, *_args(source, _BASE))
        source = f"SELECT {_BASE} FROM canvas"
        flow, file, _, unit = _args(source, _BASE)
        foreign = _args(source, _BASE)[2]
        self.assertRaises(Unsupported, extract, flow, file, foreign, unit)

    def test_unsupported_tokens_and_arms(self):
        for expr in (
            "CASE lit WHEN true THEN 'a' ELSE 'b' END",
            "CASE WHEN lit THEN 'a' END",
            _BASE.replace("lit", "brush.lit"),
            _BASE.replace("lit", "tone(lit)"),
            _BASE.replace("lit", "lit /* paint */"),
            _BASE.replace("lit", "lit -- wash\n"),
            _BASE.replace("lit", "lit\u00a0"),
            _BASE.replace("THEN ", "THEN"),
        ):
            with self.subTest(expr=expr):
                self.assertRaises(Unsupported, _project, expr)
        for value in ("NULL", "2", "lit", "E'gold'", "'a\\b'", "'red'\n'blue'", "$$dot$$",
                      "N'blue'", "'red' || 'blue'", '"ink"'):
            with self.subTest(value=value):
                self.assertRaises(Unsupported, _project, _BASE.replace("'ink'", value))

    def test_global_branch_and_input_limits(self):
        def many(count, width):
            arms = " ".join(f"WHEN shade{i % width} THEN 'rim'" for i in range(count))
            return f"CASE {arms} ELSE 'sky' END"

        self.assertEqual(len(_project(many(32, 16))[1]), 16)
        self.assertRaises(Exhausted, _project, many(17, 17))
        self.assertRaises(Exhausted, _project, many(32, 1).replace("'sky'", _BASE))

    def test_depth_and_bytes(self):
        expr = "'blue'"
        for _ in range(12):
            expr = f"CASE WHEN lit THEN {expr} ELSE 'grey' END"
        self.assertEqual(len(_project(expr)[1]), 1)
        self.assertRaises(Exhausted, _project, _BASE.replace("'ink'", expr))
        self.assertRaises(Exhausted, _project, _BASE.replace("gold", "蓝" * 5500))
        many = " OR ".join(["lit"] * 400)
        self.assertRaises(Exhausted, _project, _BASE.replace("lit", many))
