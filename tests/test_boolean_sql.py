"""Static teaching examples. No database or query execution."""
import unittest

from jstring import Inspector
from jstring.boolean_sql import extract
from jstring.dataflow import DataFlow
from jstring.structure import enclosing
from jstring.typed_calls import TypedCalls

_FILE = "shapes.sql"
_A, _B = ("input", 0), ("input", 1)


def _read(expr, names=("a",), template="SELECT {} FROM shapes"):
    source = template.format(expr)
    view = Inspector({_FILE: source})
    ev = view.evaluator
    start = len(template.split("{}")[0].encode())
    node = ev.exact_node(_FILE, start, start + len(expr.encode()))
    if node is None:
        raise AssertionError("example missing a selectable expression")
    flow = DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit)
    return extract(flow, _FILE, node, view._unit(enclosing(node), "sql"), names)


class BooleanSqlTests(unittest.TestCase):
    def test_precedence(self):
        expr = "NOT a = b IS TRUE OR b AND NOT a"
        self.assertEqual(_read(expr, ("a", "b"))[0],
                         ("or", ("not", ("is", ("eq", _A, _B), True)),
                          ("and", _B, ("not", _A))))
        self.assertEqual(_read("(NOT a) = (b IS FALSE)", ("a", "b"))[0],
                         ("eq", ("not", _A), ("is", _B, False)))
        self.assertEqual(_read("a")[0], _A)

    def test_null_and_tests(self):
        for word, value in (("TRUE", True), ("false", False), ("NULL", None), ("UNKNOWN", None)):
            self.assertEqual(_read(f"a IS {word}")[0], ("is", _A, value))
            self.assertEqual(_read(f"a IS NOT {word}")[0], ("not", ("is", _A, value)))
            if word != "UNKNOWN":
                for op in ("<>", "!="):
                    self.assertEqual(_read(f"a {op} {word}")[0], ("ne", _A, ("constant", value)))

    def test_evidence(self):
        formula, first, uses = _read("S.B OR a AND s.b", ("a", "b"),
                                     "SELECT a FROM shapes AS s WHERE {};")
        self.assertEqual(formula, ("or", _B, ("and", _A, _B)))
        self.assertEqual([(i, n.text) for i, n in uses], [(1, b"B"), (0, b"a"), (1, b"b")])
        self.assertEqual(first, (uses[1][1], uses[0][1]))
        self.assertTrue(all(n.type == "identifier" for i, n in uses))
        self.assertEqual(_read("s.a", template="SELECT {} AS visible FROM shapes s")[0], _A)

    def test_limits_and_comments(self):
        names = tuple(f"flag_{i}" for i in range(16))
        self.assertEqual(len(_read(" AND ".join(names), names)[1]), 16)
        self.assertEqual(_read("a IS /*note*/ NOT UNKNOWN")[0], ("not", ("is", _A, None)))
        with self.assertRaises(ValueError):
            _read("NOT " * 30 + "a")

    def test_rejections(self):
        for expr in ("a = a = a", "a IS TRUE IS FALSE", "a AND b", "a + 1", "a = 1",
                     "a IS DISTINCT FROM NULL", "coalesce(a, false)", "other.a"):
            with self.subTest(expr=expr), self.assertRaises(ValueError):
                _read(expr)
        for template in ("SELECT {} FROM shapes; SELECT a FROM shapes",
                         "SELECT {} AND true FROM shapes", "SELECT {} FROM shapes, colors",
                         "SELECT * FROM shapes s WHERE {}", "SELECT {} FROM shapes WHERE a"):
            with self.subTest(template=template), self.assertRaises(ValueError):
                _read("shapes.a", template=template)
        for names in ((), ("a", "a"), ("a", "b"), ("A",), ["a"], ("a", None), ("a",) * 17):
            with self.subTest(names=names), self.assertRaises(ValueError):
                _read("a", names)
