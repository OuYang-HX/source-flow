"""Boolean decisions preserve ordinary answers and expose typed failures on demand."""
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import tree_sitter_python
import tree_sitter_sql
from tree_sitter import Language, Parser

from jstring import boolean_domain, boolean_outcomes, boolean_sql
from jstring.decision_errors import Exhausted, InvalidInput, Unsupported, strict_decisions


def selection(expr=b"not x", *, sql=False):
    lang = "sql" if sql else "python"
    grammar = tree_sitter_sql if sql else tree_sitter_python
    data = b"select " + expr + b" from t" if sql else b"def f(x): return " + expr
    root = Parser(Language(grammar.language())).parse(data).root_node
    fn = root if sql else root.named_child(0)
    start = data.index(expr, 7 if sql else len(b"def f(x): return "))
    node = root.named_descendant_for_byte_range(start, start + len(expr))
    ev = SimpleNamespace(root_of=lambda _: root, language_of=lambda _: lang,
                         _data={"sample": data}, exact_node=lambda *_: node)
    return SimpleNamespace(ev=ev), "sample", node, SimpleNamespace(lang=lang, node=fn)


class BooleanIssues(TestCase):
    contract = (("x",), (False,))

    def check_failure(self, args, category, message, contract=contract):
        ordinary = boolean_outcomes.describe(*args, contract=contract)
        self.assertEqual(ordinary, boolean_outcomes.unknown(message))
        with strict_decisions(), self.assertRaises(category) as raised:
            boolean_outcomes.describe(*args, contract=contract)
        self.assertEqual(str(raised.exception), message)

    def test_answers(self):
        for args in (selection(), selection(b"x", sql=True)):
            ordinary = boolean_outcomes.describe(*args, contract=self.contract)
            self.assertEqual(ordinary["counts"], {"true": 1, "false": 1, "null": 0})
            with strict_decisions():
                self.assertEqual(boolean_outcomes.describe(*args, contract=self.contract), ordinary)

    def test_contract_and_structure(self):
        self.check_failure(selection(), InvalidInput, "expected explicit Boolean inputs", None)
        self.check_failure(selection(), Unsupported, "nullable Boolean inputs require SQL",
                           (("x",), (True,)))
        self.check_failure(selection(b"x + x"), Unsupported, "unsupported boolean expression")
        self.check_failure(selection(b"y", sql=True), Unsupported,
                           "expected exact SQL Boolean column bindings")

    def test_limits(self):
        self.check_failure(selection(b"not " * 65 + b"x"), Exhausted,
                           "boolean expression limit exceeded")
        args = selection(b"x", sql=True)
        args[0].ev._data["sample"] += b" " * 16384
        self.check_failure(args, Exhausted, "SQL Boolean expression limit exceeded")
        formula = ("input", 0)
        with strict_decisions():
            self.assertEqual(boolean_domain.solve(formula, (False,) * 16)["counts"]["true"], 32768)
            with self.assertRaises(Exhausted):
                boolean_domain.solve(formula, (True,) * 11)
            for _ in range(257):
                formula = ("not", formula)
            with self.assertRaises(Exhausted):
                boolean_domain.solve(formula, (False,))

    def test_recursion(self):
        with patch.object(boolean_outcomes, "solve", side_effect=RecursionError):
            self.check_failure(selection(), Exhausted, "Boolean nesting limit exceeded")
        with patch.object(boolean_sql, "_lexical", side_effect=RecursionError):
            self.check_failure(selection(b"x", sql=True), Exhausted,
                               "SQL Boolean expression limit exceeded")

    def test_unexpected_error_propagates(self):
        error = ValueError("boolean formula limit")
        with patch.object(boolean_outcomes, "solve", side_effect=error):
            with strict_decisions(), self.assertRaises(ValueError) as raised:
                boolean_outcomes.describe(*selection(), contract=self.contract)
            self.assertIs(raised.exception, error)
