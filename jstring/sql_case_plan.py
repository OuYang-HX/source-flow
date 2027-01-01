"""Extract one PostgreSQL searched CASE with Boolean inputs and UTF-8 text leaves.

Assume standard PostgreSQL 18 Boolean operators and transform_null_equals off.
No query is executed, and no catalog or runtime conversion is inferred.
"""
from __future__ import annotations

from tree_sitter import Node

from .boolean_sql import _Formula
from .decision_errors import Exhausted, Unsupported
from .sql_predicate import _query
from .sql_projection import _Budget, _STRING, _Unknown, _budget, _name, _need, _parts


_SITE = "expected a complete single-table SQL CASE projection"
_SYNTAX = "unsupported SQL text CASE syntax"
_LIMIT = "SQL text CASE limit exceeded"
_SPACE = b" \t\r\n\f"


def _lexical(root, data):
    """Account for every byte, including gaps between the grammar's tokens."""
    pending = [(root, 0)]
    end, word = 0, False
    while pending:
        node, depth = pending.pop()
        _budget(depth <= 64, _LIMIT)
        _need(not node.is_extra and not node.is_missing, _SYNTAX)
        if node.child_count and node.type != "literal":
            pending.extend((child, depth + 1) for child in reversed(node.children))
            continue
        start, kind = node.start_byte, node.type
        _need(end <= start < node.end_byte and not data[end:start].strip(_SPACE), _SYNTAX)
        token = data[start:node.end_byte]
        keyword = kind.startswith("keyword_")
        current = keyword or kind in {"identifier", "literal"}
        _need(not (word and current and start == end), _SYNTAX)
        if keyword:
            _need(token.lower() == kind[8:].encode(), _SYNTAX)
        elif kind == "identifier":
            _need(not token.startswith(b'"'), _SYNTAX)
            _name(node)
        elif kind == "literal":
            # Reject string prefixes, implicit newline concatenation and escapes.
            _need(token.lower() in {b"true", b"false", b"null"} or _STRING.fullmatch(token), _SYNTAX)
        else:
            _need(kind in {"(", ")", ".", "=", "!=", "<>", ";"} and token == kind.encode(), _SYNTAX)
        end, word = node.end_byte, current
    _need(not data[end:].strip(_SPACE), _SYNTAX)


class _Plan:
    def __init__(self, visible):
        self.visible = visible
        self.inputs = {}
        self.first = {}
        self.notes = []
        self.arms = 0

    def condition(self, node):
        # Share the inference tables, but keep each WHEN's token cursor local.
        # A constant WHEN is legal if the projection as a whole uses a column.
        parser = _Formula(node, self.visible, None)
        parser.inputs = self.inputs
        parser.first = self.first
        formula = parser.disjunction()
        _need(parser.index == len(parser.tokens), _SYNTAX)
        self.notes.append(("condition", node))
        return formula

    def visit(self, node, depth):
        if node.type == "literal":
            raw = node.text
            _need(_STRING.fullmatch(raw), _SYNTAX)
            self.notes.append(("text literal", node))
            return ("text", raw[1:-1].replace(b"''", b"'").decode("utf-8"))
        _need(node.type == "case", _SYNTAX)
        _budget(depth < 12, _LIMIT)
        parts = _parts(node)
        _need(len(parts) >= 8 and parts[0].type == "keyword_case"
              and parts[-3].type == "keyword_else" and parts[-1].type == "keyword_end", _SYNTAX)
        arms = parts[1:-3]
        _need(len(arms) % 4 == 0, _SYNTAX)
        self.arms += len(arms) // 4
        _budget(self.arms <= 32, _LIMIT)
        branches = []
        for index in range(0, len(arms), 4):
            when, condition, then, value = arms[index:index + 4]
            _need(when.type == "keyword_when" and then.type == "keyword_then", _SYNTAX)
            formula = self.condition(condition)
            branches.append((formula, self.visit(value, depth + 1)))
        return ("case", tuple(branches), self.visit(parts[-2], depth + 1))


def extract(flow, file: str, node: Node, unit):
    """Return the tree, first column occurrences and evidence in source order."""
    try:
        ev = getattr(flow, "ev", None)
        _need(ev is not None and type(file) is str and ev.language_of(file) == "sql", _SITE)
        root = ev.root_of(file)
        _need(root and root.type == "program" and not root.has_error
              and getattr(unit, "node", None) == root and getattr(unit, "lang", None) == "sql", _SITE)
        data = ev._data[file]
        _budget(len(data) <= 16384 and root.descendant_count <= 1024, _LIMIT)
        _need(isinstance(node, Node) and node.type == "case" and b"\0" not in data
              and ev.exact_node(file, *node.byte_range) == node, _SITE)
        _lexical(root, data)
        expr, site, visible = _query(root, node)
        _need(expr == node and site == "select", _SITE)
        plan = _Plan(visible)
        tree = plan.visit(expr, 0)
        _need(1 <= len(plan.first) == len(plan.inputs) <= 16, _SYNTAX)
        declarations = tuple(plan.first[i] for i in range(len(plan.inputs)))
        return tree, declarations, tuple(plan.notes)
    except (_Budget, RecursionError):
        raise Exhausted(_LIMIT) from None
    except (_Unknown, UnicodeError):
        raise Unsupported(_SYNTAX) from None
