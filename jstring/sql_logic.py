"""SQLite integer and NULL projections over at most one constant input row."""
from __future__ import annotations

import re
from operator import add, eq, ge, gt, le, lt, mul, ne, sub

from tree_sitter import Node

from .structure import position


# SQLite precedence, low to high. A broad SQL grammar may attach NOT more
# tightly than SQLite does. Check every unparenthesized edge before using it.
_RANK = {op: rank for rank, group in enumerate((
    ("or",), ("and",), ("not",), ("=", "<>", "!=", "is", "is not"),
    ("<", "<=", ">", ">="), ("+", "-"), ("*", "/", "%"),
), 1) for op in group}
_PLAIN = {"=": eq, "<>": ne, "!=": ne, "<": lt, "<=": le, ">": gt, ">=": ge,
          "+": add, "-": sub, "*": mul}
_KEYWORDS = {b"null": None, b"false": 0, b"true": 1}
# The generic parser accepts e.g. 1AND as two tokens. This subset has no
# identifiers, comments, real numbers or quoted text to exempt from the check.
_UNSUPPORTED = re.compile(rb"[^a-zA-Z0-9()+*/%<>=!; \t\r\n\f-]|[0-9][a-zA-Z]|[a-zA-Z][0-9]|--|/\*")


def _require(condition, reason="unsupported SQLite projection"):
    if not condition:
        raise ValueError(reason)


def _parts(node, *kinds):
    parts = node.children
    _require(tuple(p.type for p in parts) == kinds)
    return parts


def _bounded(value):
    # A strict subset of SQLite INTEGER that survives JSON number consumers.
    _require(abs(value) < 1 << 53, "SQL integer outside exact range")
    return int(value)


def _binary(op, a, b, right):
    if op in {"is", "is not"}:
        # SQLite gives bare TRUE and FALSE on the right of IS special meaning.
        _require(right.type == "literal", "expected literal on right of IS")
        if right.text.lower() in {b"true", b"false"}:
            same = a is not None and bool(a) == bool(b)
        else:
            same = a == b
        return int(same == (op == "is"))
    if op == "and" and (a == 0 or b == 0):
        return 0
    if op == "or" and (a or b):
        return 1
    if a is None or b is None:
        return None
    if op in {"and", "or"}:
        return int(op == "and")
    if op in {"/", "%"}:
        if not b:
            return None
        quotient = abs(a) // abs(b)
        if (a < 0) != (b < 0):
            quotient = -quotient
        return quotient if op == "/" else a - quotient * b
    return _bounded(_PLAIN[op](a, b))


def _case(parts, depth):
    _require(len(parts) >= 6 and parts[0].type == "keyword_case" and parts[-1].type == "keyword_end")
    simple = parts[1].type != "keyword_when"
    base = _expr(parts[1], depth) if simple else None
    has_else = parts[-3].type == "keyword_else"
    arms = parts[2 if simple else 1:-3 if has_else else -1]
    _require(4 <= len(arms) <= 32 and len(arms) % 4 == 0, "unsupported SQL CASE arms")
    # Prove that every arm belongs to the constant subset. Unselected arms
    # still must not hide unresolved columns or introduce aggregation.
    found = False
    result = _expr(parts[-2], depth) if has_else else None
    for i in range(0, len(arms), 4):
        when, test, then, value = arms[i:i + 4]
        _require(when.type == "keyword_when" and then.type == "keyword_then")
        key = _expr(test, depth)
        branch = _expr(value, depth)
        if not found and key is not None and (key == base if simple else key != 0):
            result, found = branch, True
    return result


def _expr(node, depth=0, minimum=0):
    _require(depth <= 24, "SQL expression depth limit exceeded")
    if node.type == "literal":
        raw = node.text.lower()
        if raw in _KEYWORDS:
            return _KEYWORDS[raw]
        _require(re.fullmatch(rb"[+-]?[0-9]{1,16}", raw), "expected decimal integer or NULL")
        return _bounded(int(raw))
    if node.type == "parenthesized_expression":
        parts = node.children
        _require(len(parts) == 3 and parts[0].type == "(" and parts[2].type == ")")
        return _expr(parts[1], depth + 1)
    if node.type == "case":
        return _case(node.children, depth + 1)
    if node.type == "unary_expression" and node.child_count == 2:
        token, operand = node.children
        op = token.text.lower()
        _require(op in {b"not", b"+", b"-"}, "unsupported SQL unary operator")
        rank = _RANK["not"] if op == b"not" else 8
        _require(rank >= minimum, "ambiguous SQL precedence, add parentheses")
        value = _expr(operand, depth + 1, rank)
        if value is None or op == b"+":
            return value
        return -value if op == b"-" else int(not value)
    _require(node.type == "binary_expression" and node.child_count == 3, "expected closed SQL expression")
    left, token, right = node.children
    op = " ".join(token.text.decode().lower().split())
    _require(op in _RANK and op != "not", "unsupported SQL binary operator")
    rank = _RANK[op]
    _require(rank >= minimum, "ambiguous SQL precedence, add parentheses")
    # SQLite binary operators in this subset associate to the left.
    a = _expr(left, depth + 1, rank)
    b = _expr(right, depth + 1, rank + 1)
    return _binary(op, a, b, right)


def _projection(select):
    _, columns = _parts(select, "keyword_select", "select_expression")
    term, = _parts(columns, "term")
    value = term.child_by_field_name("value")
    _require(value and term.children == [value], "expected one unaliased SQL expression")
    return value


def _source(clause):
    parts = clause.children
    _require(clause.type == "from" and [part.type for part in parts] in (
        ["keyword_from", "relation"], ["keyword_from", "relation", "where"]))
    subquery, = _parts(parts[1], "subquery")
    _, select, _ = _parts(subquery, "(", "select", ")")
    seed = _projection(select)
    _expr(seed)
    if len(parts) == 2:
        return seed, None
    where = parts[-1].children
    _require(len(where) == 2 and where[0].type == "keyword_where")
    return seed, where[1]


def describe(flow, file: str, node: Node, unit) -> dict:
    """Describe a complete single-column result. NULL and no row are distinct."""
    try:
        root = flow.ev.root_of(file)
        _require(root and root.type == "program" and not root.has_error and unit.node == root
                 and unit.lang == flow.ev.language_of(file) == "sql" and isinstance(node, Node),
                 "expected SQL snapshot")
        source = flow.ev._data[file]  # Include leading whitespace outside the syntax root.
        _require(root.descendant_count <= 512 and len(source) <= 8192, "SQL query limit exceeded")
        _require(not _UNSUPPORTED.search(source) and flow.ev.exact_node(file, *node.byte_range) == node,
                 "unsupported SQL source or selection")
        _require(root.child_count in {1, 2} and (root.child_count == 1 or root.child(1).type == ";"),
                 "expected one SQL statement")
        stmt = root.child(0)
        _require(stmt.type == "statement" and stmt.child_count in {1, 2} and stmt.child(0).type == "select")
        select = stmt.child(0)
        projection = _projection(select)
        _require(node in {root, stmt, select} or node.byte_range == projection.byte_range,
                 "select the outer projection or statement")
        sites = [("statement", stmt), ("projection", projection)]
        truth = "absent"
        if stmt.child_count == 2:
            seed, test = _source(stmt.child(1))
            # An unaliased constant may supply its expression text as a column
            # name. A visible TRUE/FALSE can change the meaning of IS TRUE.
            label = seed.text.lower()
            if label in {b"true", b"false"}:
                _require(label not in projection.text.lower() and (not test or label not in test.text.lower()),
                         "ambiguous SQL boolean name")
            sites.append(("input", seed))
            if test is not None:
                sites.append(("filter", test))
                condition = _expr(test)
                truth = "null" if condition is None else "true" if condition else "false"
        value = _expr(projection)
        kept = truth in {"absent", "true"}
        evidence = [dict(file=file, role=role, **position(site)) for role, site in sites]
        result = dict(complete=True, reasons=[], evidence=evidence, filterTruth=truth,
                      rowCount=int(kept), kind="no-row")
        if kept:
            result.update(kind="null" if value is None else "integer", value=value)
        return result
    except ValueError as exc:
        return dict(complete=False, reasons=[str(exc)], kind="unknown", evidence=[])
