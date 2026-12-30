"""Group proven local SELECT output labels under PostgreSQL's UTF-8 model.

This is a fact about a single syntactic list. It neither resolves input
columns against a catalog nor treats duplicate output names as errors.
"""
from __future__ import annotations

import re

from tree_sitter import Node

from .sql_indexes import _EXCLUDED
from .sql_projection import _QUOTED, _Unknown, _items, _kinds, _need, _parts, _tokens
from .structure import position


_WORD = re.compile(rb"[A-Za-z_\x80-\xff][A-Za-z_0-9$\x80-\xff]*")
_SITE = "expected SELECT keyword or direct SELECT list"
_SCOPE = "expected one simple PostgreSQL SELECT block"
_STAR = "wildcard output requires column expansion"
_GENERATED = "generated output label not modeled"
_MODEL = ("PostgreSQL 18 SELECT output labels", "UTF-8, 63-byte identifier limit")


def _identifier(node, *, allow_keyword=False):
    # The host grammar also accepts other dialects' delimiters. In ordinary
    # PostgreSQL a double-quoted token is an identifier, even if this grammar
    # has marked an unqualified occurrence as a literal.
    token = node.text
    quoted = token.startswith(b'"')
    if quoted:
        _need(node.type in {"identifier", "literal"} and _QUOTED.fullmatch(token),
              "invalid delimited output name")
        raw = token[1:-1].replace(b'""', b'"')
    else:
        _need(node.type == "identifier" and _WORD.fullmatch(token), "unsupported output name")
        raw = token.lower()  # bytes.lower only folds ASCII in a UTF-8 name.
        _need(allow_keyword or raw not in _EXCLUDED, "ambiguous PostgreSQL name")
    if len(raw) <= 63:
        return raw, quoted, False
    # The whole snapshot has validated UTF-8. Only the last character of this
    # byte prefix can be incomplete. Never skip it and then resume copying.
    return raw[:63].decode("utf-8", "ignore").encode("utf-8"), quoted, True


def _leading(node):
    while node.child_count:
        node = node.child(0)
    return node


def _terms(select):
    scope = select.parent
    _need(scope is not None and scope.type in {"statement", "subquery"}, _SCOPE)
    parts = _parts(scope)
    if scope.type == "subquery":
        _need(parts[0].type == "(" and parts[-1].type == ")", _SCOPE)
        parts = parts[1:-1]
    if parts and parts[-1].type == "from":
        parts = parts[:-1]
    _need(parts and parts[-1] == select, _SCOPE)
    if len(parts) > 1:
        _need(parts[0].type == "keyword_with", _SCOPE)
        _items(parts[1:-1], "cte")
    parts = _parts(select)
    _need(_kinds(parts) in {("keyword_select", "select_expression"),
                             ("keyword_select", "keyword_all", "select_expression"),
                             ("keyword_select", "keyword_distinct", "select_expression")}, _SCOPE)
    # A multi-dialect parse may put ON (...) in the first term as if it were
    # a function call. Its following column then appears to be an alias.
    if parts[1].type == "keyword_distinct":
        _need(_leading(parts[-1]).text.lower() != b"on", "unsupported DISTINCT ON projection")
    return _items(_parts(parts[-1]), "term"), len(parts) == 2


def _value(term, allow_all):
    """Separate the SELECT ALL modifier if attached to the first operand."""
    value = term.child_by_field_name("value")
    _need(value is not None and _parts(term)[0] == value)
    first = _leading(value)
    if first.type != "keyword_all":
        return value, value
    # This grammar can put ALL on the leftmost operand of a larger
    # expression. Only a leading keyword at the list boundary is a modifier.
    unary = first.parent
    _need(allow_all and unary.type == "unary_expression", _SCOPE)
    operand = unary.child_by_field_name("operand")
    _need(operand is not None and _parts(unary) == (first, operand), _SCOPE)
    _need(_leading(operand).type != "keyword_all", _SCOPE)
    return operand if unary == value else value, operand


def _inherited(value):
    if value.type == "literal" and value.text.startswith(b'"'):
        return value
    if value.type != "field":
        return None
    parts = _parts(value)
    _need(_kinds(parts) in {("identifier",), ("object_reference", ".", "identifier")})
    if len(parts) > 1:
        path = _parts(parts[0])
        _need(_kinds(path) in {("identifier",), ("identifier", ".", "identifier")})
        for part in path[::2]:
            _identifier(part)
    return parts[-1]


def _label(term, value):
    parts = _parts(term)
    alias = term.child_by_field_name("alias")
    inner = value
    while inner.type == "parenthesized_expression":
        wrapped = _parts(inner)
        _need(len(wrapped) == 3 and wrapped[0].type == "(" and wrapped[-1].type == ")")
        inner = wrapped[1]
    if alias is not None:
        _need(parts[-1] == alias and _kinds(parts[1:]) in {("identifier",), ("keyword_as", "identifier")})
        _need(inner.type != "all_fields", "unsupported alias on wildcard expansion")
        return alias, "alias", len(parts) == 3
    _need(len(parts) == 1)
    return _inherited(inner), "column", False


def _collect(file, select):
    def site(node, start=None):
        where = dict(file=file, **position(node))
        if start is not None:
            where["line"] = start.start_point.row + 1
            where["byteOffset"]["start"] = start.start_byte
        return where

    terms, plain = _terms(select)
    items, labels, expressions, spellings, reasons = [], {}, {}, [], []
    for index, term in enumerate(terms, 1):
        value, start = _value(term, plain and index == 1)
        name, via, after_as = _label(term, value)
        entry = dict(ordinal=index, projection=site(term, start), value=site(value, start),
                     label=None, via="unknown", quoted=None, truncated=None)
        if name is not None:
            key, quoted, clipped = _identifier(name, allow_keyword=after_as)
            entry.update(label=site(name), via=via, quoted=quoted, truncated=clipped)
            labels.setdefault(key, []).append(index)
        else:
            reason = _STAR if value.type == "all_fields" else _GENERATED
            if reason not in reasons:
                reasons.append(reason)
        spelling = value.text[start.start_byte - value.start_byte:]
        expressions.setdefault(spelling, []).append(index)
        spellings.append(spelling)
        items.append(entry)

    # Compare original bytes without evaluating an expression or exporting
    # text. Ordinals address syntax items only, never expanded result columns.
    repeated = [indices for indices in expressions.values() if len(indices) > 1]
    groups = []
    for indices in labels.values():
        if len(indices) > 1:
            aliases = [i for i in indices if items[i - 1]["via"] == "alias"]
            same = len({spellings[i - 1] for i in indices}) == 1
            groups.append(dict(ordinals=indices, aliases=aliases, sameExpressionBytes=same))
    return dict(complete=not reasons, reasons=reasons, assumptions=list(_MODEL),
                status="duplicate" if groups else "unknown" if reasons else "unique",
                items=items, groups=groups, expressionGroups=repeated)


def describe(flow, file, node, unit):
    """Report confirmed groups at one SELECT, withholding uniqueness on gaps."""
    site = position(node) if isinstance(node, Node) else dict(line=None, byteOffset=None)
    try:
        _need(isinstance(node, Node) and node.type in {"keyword_select", "select"}, _SITE)
        _need(type(file) is str and len(file) <= 512, _SITE)
        ev = flow.ev
        root = ev.root_of(file)
        _need(root and root.type == "program" and not root.has_error and getattr(unit, "node", None) == root
              and unit.lang == ev.language_of(file) == "sql", "expected a parsed SQL snapshot")
        _need(ev.exact_node(file, *node.byte_range) == node, "SQL selection outside snapshot")
        data = ev._data[file]
        _need(len(data) <= 32768 and root.descendant_count <= 4096, "SQL name budget exceeded")
        select = node if node.type == "select" else node.parent
        _need(select and select.type == "select", _SITE)
        _need(b"\0" not in data)
        _tokens(root, data)
        # An explicit alias does not legitimize a backtick- or bracket-
        # delimited identifier elsewhere in its projection.
        pending = [select]
        while pending:
            part = pending.pop()
            if part.type == "identifier":
                _identifier(part, allow_keyword=True)
            else:
                pending.extend(part.named_children)
        result = _collect(file, select)
    except _Unknown as exc:
        result = dict(complete=False, reasons=[str(exc)], assumptions=[], status="unknown",
                      items=[], groups=[], expressionGroups=[])
    return dict(kind="projection-names", **site, **result)
