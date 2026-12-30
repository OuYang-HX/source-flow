"""Evaluate a selected output slot in one table-free SQLite SELECT.

Every output, including unselected siblings, must be a closed scalar. Only
top-level comments outside the statement and explicit AS names extend the
lexical language of sqlite_scalar. No sequence of rewritten SQL is parsed.
"""
from __future__ import annotations

import re

from .decision_errors import InvalidInput, InvalidSource
from .sql_indexes import _EXCLUDED, _IDENTIFIER
from .sqlite_scalar import _BAD, _budget, _check, _expr
from .structure import position

_SPACE = b" \t\n\r\f"
# Conservative exclusions for bare aliases. The grammar spans several
# dialects. An alias is never used to resolve an expression by name.
_RESERVED = _EXCLUDED | frozenset(b"""
abort action add after alter always attach autoincrement before begin between by
cascade column commit conflict database deferred delete detach each escape
exclude exclusive explain fail first following generated glob groups if ignore
immediate index indexed insert instead key last match materialized no nothing
nulls of others partition plan pragma preceding query raise range recursive
regexp reindex release rename replace restrict rollback row rows savepoint
set temp temporary ties to transaction trigger unbounded update vacuum view virtual
""".split())


def _gap(source, left, right):
    _check(left <= right and not source[left:right].strip(_SPACE), "unexpected SQL token")
    if (0 < left == right < len(source)
            and (source[left-1:left].isalnum() or source[left-1:left] == b"_")
            and (source[right:right+1].isalnum() or source[right:right+1] == b"_")):
        raise InvalidSource("joined SQL words or numbers")


def _statement(root, source):
    """Only accept complete comments where the syntax root put them."""
    parts = []
    end = 0
    for child in root.children:
        _gap(source, end, child.start_byte)
        end = child.end_byte
        if child.type == "comment":
            token = child.text
            _check(token.startswith(b"--") and b"\n" not in token
                   and b"\r" not in token.removesuffix(b"\r")
                   and (end == len(source) or source[end:end+1] == b"\n" or source[end:end+2] == b"\r\n"),
                   "unsupported SQL line comment")
        elif child.type == "marginalia":
            token = child.text
            _check(len(token) >= 4 and token.startswith(b"/*") and token.endswith(b"*/")
                   and not any(op in token[2:-2] for op in (b"/*", b"*/")), "unsupported SQL block comment")
        else:
            parts.append(child)
    _gap(source, end, len(source))
    _check(len(parts) in (1, 2) and (len(parts) == 1 or parts[1].type == ";"))
    stmt = parts[0]
    _check(stmt.type == "statement" and stmt.child_count == 1)
    select = stmt.child(0)
    _check(select.type == "select" and select.child_count == 2 and select.child(0).type == "keyword_select"
           and select.child(0).text.lower() == b"select")
    columns = select.child(1)
    _check(columns.type == "select_expression" and columns.child_count % 2 == 1)
    _budget(columns.child_count <= 31)
    parts = columns.children
    _check(all(token.type == "," and token.text == b"," for token in parts[1::2]))
    # Inspect leaves, not just named nodes. A permissive multi-dialect
    # parser may split a single SQLite word into several syntax tokens.
    stack = [stmt]
    end = stmt.start_byte
    while stack:
        item = stack.pop()
        _check(not item.is_missing and item.type not in {"comment", "marginalia"})
        # Signed integer literals may expose just the sign as a child.
        # _expr validates the full token, including the hidden digits.
        if item.child_count and item.type != "literal":
            stack.extend(reversed(item.children))
        else:
            _gap(source, end, item.start_byte)
            end = item.end_byte
    _gap(source, end, stmt.end_byte)
    return stmt, parts[::2]


def _value(term):
    _check(term.type == "term" and term.child_count in (1, 3))
    value = term.child_by_field_name("value")
    _check(value is not None and term.child(0) == value and not _BAD.search(value.text))
    if term.child_count == 3:
        name = term.child(2)
        _check(term.child(1).type == "keyword_as" and term.child(1).text.lower() == b"as"
               and name == term.child_by_field_name("alias") and name.type == "identifier"
               and _IDENTIFIER.fullmatch(name.text) and name.text.lower() not in _RESERVED,
               "expected a simple explicit SQL alias")
    return value


def describe(flow, file, node, unit, *, contract):
    ev = flow.ev
    root = ev.root_of(file)
    _check(unit.lang == ev.language_of(file) == "sql" and root and unit.node == root and root.type == "program")
    if root.has_error:
        raise InvalidSource("SQL parse error")
    source = ev._data[file]
    _budget(len(source) <= 8192 and root.descendant_count <= 512)
    _check(b"\0" not in source and ev.exact_node(file, *node.byte_range) == node)
    stmt, terms = _statement(root, source)
    selected = None
    for i, term in enumerate(terms, 1):
        expr = _value(term)
        value = _expr(expr)
        if node.byte_range in (expr.byte_range, term.byte_range):
            selected = (i, expr, value)
    if selected is None:
        raise InvalidInput("select one complete outer SQL result column or its entire expression")
    ordinal, projection, value = selected
    sites = (("statement", stmt), ("projection", projection))
    return dict(complete=True, reasons=[], kind="null" if value is None else "integer", value=value,
                ordinal=ordinal, columns=len(terms), rowCount=1, filterTruth="absent",
                assumptions=dict(contract),
                evidence=[dict(file=file, role=role, **position(site)) for role, site in sites])
