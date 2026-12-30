"""Source-only PostgreSQL Boolean formulas with native operators and transform_null_equals off."""
from __future__ import annotations

import re

from tree_sitter import Node

from .decision_errors import Exhausted, Unsupported, is_strict
from .sql_predicate import _field, _lexical, _query, _tokens
from .sql_projection import _Budget, _Unknown, _budget, _name, _need

_SITE = "expected a complete SQL Boolean projection or WHERE condition"
_SYNTAX = "unsupported SQL Boolean expression"
_BIND = "expected exact SQL Boolean column bindings"
_LIMIT = "SQL Boolean expression limit exceeded"
_CONSTANT = {b"true": True, b"false": False, b"null": None}
_TEST = {**_CONSTANT, b"unknown": None}
_EQUALITY = {"=": "eq", "!=": "ne", "<>": "ne"}
_SYSTEM = {"tableoid", "xmin", "xmax", "cmin", "cmax", "ctid"}


def _valid_column(name):
    return (type(name) is str and len(name) <= 63 and re.fullmatch("[a-z_][a-z0-9_]*", name)
            and name not in _SYSTEM)


class _Formula:
    """Regroup validated tokens because generic SQL attaches NOT and IS differently."""

    def __init__(self, expr, visible, names):
        self.tokens = _tokens(expr)
        self.visible = visible
        self.infer = names is None
        self.inputs = {name.encode(): i for i, name in enumerate(names or ())}
        self.first = {}
        self.uses = []
        self.index = 0

    def take(self, kind):
        if self.index == len(self.tokens) or self.tokens[self.index].type != kind:
            return False
        self.index += 1
        return True

    def pop(self):
        _need(self.index < len(self.tokens), _SYNTAX)
        self.index += 1
        return self.tokens[self.index - 1]

    def atom(self):
        if self.take("("):
            value = self.disjunction()
            _need(self.take(")"), _SYNTAX)
            return value
        token = self.pop()
        if token.type == "literal":
            key = token.text.lower()
            _need(key in _CONSTANT, _SYNTAX)
            return ("constant", _CONSTANT[key])
        _need(token.type == "field", _SYNTAX)
        column = _field(token, self.visible)
        name = _name(column)
        if self.infer and name not in self.inputs:
            _need(name.isascii() and _valid_column(name.decode("ascii")), _BIND)
            _budget(len(self.inputs) < 16, "SQL Boolean column limit exceeded")
            self.inputs[name] = len(self.inputs)
        _need(name in self.inputs, _BIND)
        ordinal = self.inputs[name]
        self.first.setdefault(ordinal, column)
        self.uses.append((ordinal, column))
        return ("input", ordinal)

    def factor(self):
        count = 0
        while self.take("keyword_not"):
            count += 1
        value = self.atom()
        # Each nonassociative level can occur once without parentheses.
        for kind, op in _EQUALITY.items():
            if self.take(kind):
                value = (op, value, self.atom())
                break
        if self.take("keyword_is"):
            negate = self.take("keyword_not")
            target = self.pop().text.lower()
            _need(target in _TEST, _SYNTAX)
            value = ("is", value, _TEST[target])
            if negate:
                value = ("not", value)
        for _ in range(count):
            value = ("not", value)
        return value

    def conjunction(self):
        value = self.factor()
        while self.take("keyword_and"):
            value = ("and", value, self.factor())
        return value

    def disjunction(self):
        value = self.conjunction()
        while self.take("keyword_or"):
            value = ("or", value, self.conjunction())
        return value

    def extract(self):
        value = self.disjunction()
        _need(self.index == len(self.tokens), _SYNTAX)
        _need(self.first and len(self.first) == len(self.inputs), _BIND)
        return value, tuple(self.first[i] for i in range(len(self.inputs))), tuple(self.uses)


def extract(flow, file: str, node: Node, unit, names: tuple[str, ...] | None):
    """Bind by caller order or, with None, by first use in this expression."""
    try:
        if names is not None:
            _need(type(names) is tuple and 1 <= len(names) <= 16
                  and all(map(_valid_column, names)) and len(set(names)) == len(names), _BIND)
        ev = getattr(flow, "ev", None)
        _need(ev is not None and type(file) is str and isinstance(node, Node), _SITE)
        root = ev.root_of(file)
        _need(root and root.type == "program" and not root.has_error
              and getattr(unit, "node", None) == root and getattr(unit, "lang", None) == "sql"
              and ev.language_of(file) == "sql", _SITE)
        source = ev._data[file]
        if len(source) > 16384 or root.descendant_count > 1024:
            raise (Exhausted if is_strict() else ValueError)(_LIMIT)
        _need(b"\0" not in source and ev.exact_node(file, *node.byte_range) == node, _SITE)
        _lexical(root, source)
        # A bare column has a nested identifier at exactly the same span.
        if node.type == "identifier" and node.parent and node.parent.type == "field":
            _need(node.parent.byte_range == node.byte_range, _SITE)
            node = node.parent
        expr, _, visible = _query(root, node)
        _need(expr == node, _SITE)
        return _Formula(expr, visible, names).extract()
    except _Budget as exc:
        raise (Exhausted if is_strict() else ValueError)(str(exc)) from None
    except _Unknown as exc:
        raise (Unsupported if is_strict() else ValueError)(str(exc)) from None
    except RecursionError:
        raise (Exhausted if is_strict() else ValueError)(_LIMIT) from None
