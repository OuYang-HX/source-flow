"""Closed, table-free SQLite projections under an explicit builtin contract.

See sqlite.org/lang_expr.html and sqlite.org/lang_corefunc.html. This is a
proof over all subexpressions, including those skipped by short-circuiting.
"""
import re

from .decision_errors import Exhausted, InvalidInput, InvalidSource, Unsupported
from .sql_logic import _KEYWORDS, _PLAIN, _RANK, _binary, _bounded
from .structure import position


# Reject comments, glued words/numbers and dialect-specific tokens. Also
# check word boundaries in the tree: a grammar can split SELECTNULL.
_BAD = re.compile(rb"[^a-zA-Z0-9(),+*/%<>=!; \t\r\n\f-]|[0-9][a-zA-Z]|[a-zA-Z][0-9]|--|/\*")
_PREDICATE = _RANK["="]


def _check(test, message="outside closed SQLite expressions"):
    if not test:
        raise Unsupported(message)


def _budget(test):
    if not test:
        raise Exhausted("SQLite projection limit exceeded")


def _integer(value):
    _check(abs(value) < 1 << 53, "SQL integer outside exact range")
    return _bounded(value)


def _apply(op, a, b, right):
    # Check the two legacy preconditions explicitly. Unexpected ValueErrors
    # from the shared evaluator must remain visible to callers.
    if op in ("is", "is not"):
        _check(right.type == "literal")
    if op in ("+", "-", "*") and a is not None and b is not None:
        _integer(_PLAIN[op](a, b))
    return _binary(op, a, b, right)


def _term(node):
    _check(node.type == "term" and node.child_count == 1
           and node.child(0) == node.child_by_field_name("value"))
    return node.child(0)


def _values(parts, depth, terms=False):
    _check(len(parts) >= 2 and parts[0].type == "(" and parts[-1].type == ")")
    items = parts[1:-1]
    _check(not items or len(items) % 2 == 1)
    _check(all(comma.type == "," for comma in items[1::2]))
    _budget(len(items[::2]) <= 16)
    return [_expr(_term(item) if terms else item, depth) for item in items[::2]]


def _call(parts, depth):
    ref = parts[0]
    _check(ref.type == "object_reference" and ref.child_count == 1
           and ref.child(0).type == "identifier")
    name = ref.text.lower()
    _check(name in (b"coalesce", b"ifnull", b"nullif", b"iif"))
    args = _values(parts[1:], depth, terms=True)
    if name == b"iif":
        _check(len(args) == 3)
        return args[1] if args[0] else args[2]
    _check(len(args) >= 2 if name == b"coalesce" else len(args) == 2)
    if name == b"nullif":
        return None if args[0] == args[1] else args[0]
    return next((v for v in args if v is not None), None)


def _case(parts, depth):
    _check(len(parts) >= 6 and parts[0].type == "keyword_case" and parts[-1].type == "keyword_end")
    simple = parts[1].type != "keyword_when"
    base = _expr(parts[1], depth) if simple else None
    fallback = parts[-3].type == "keyword_else"
    arms = parts[2 if simple else 1:-3 if fallback else -1]
    _check(arms and len(arms) % 4 == 0)
    _budget(len(arms) <= 4 * 16)
    result = _expr(parts[-2], depth) if fallback else None
    # Reverse order gives the first match priority without skipping checks.
    for i in reversed(range(0, len(arms), 4)):
        when, key, then, branch = arms[i:i + 4]
        _check(when.type == "keyword_when" and then.type == "keyword_then")
        test, value = _expr(key, depth), _expr(branch, depth)
        if test is not None and (test == base if simple else test != 0):
            result = value
    return result


def _expr(node, depth=0, minimum=0):
    _budget(depth <= 24)
    parts = node.children
    if node.type == "literal":
        raw = node.text.lower()
        if raw in _KEYWORDS:
            return _KEYWORDS[raw]
        _check(re.fullmatch(rb"[+-]?[0-9]{1,16}", raw))
        return _integer(int(raw))
    depth += 1
    if node.type == "parenthesized_expression":
        _check(len(parts) == 3 and parts[0].type == "(" and parts[-1].type == ")")
        return _expr(parts[1], depth)
    if node.type == "case":
        return _case(parts, depth)
    if node.type == "invocation":
        return _call(parts, depth)
    if node.type == "unary_expression" and len(parts) == 2:
        op = parts[0].text.lower()
        _check(op in (b"not", b"+", b"-"))
        rank = _RANK["not"] if op == b"not" else 8
        _check(rank >= minimum)
        v = _expr(parts[1], depth, rank)
        if v is None or op == b"+":
            return v
        return -v if op == b"-" else int(not v)
    if node.type == "between_expression":
        _check(len(parts) in (5, 6) and _PREDICATE >= minimum)
        negative = len(parts) == 6
        _check(not negative or parts[1].type == "keyword_not")
        _check(parts[-4].type == "keyword_between" and parts[-2].type == "keyword_and")
        x = _expr(parts[0], depth, _PREDICATE)
        lo = _expr(parts[-3], depth, _PREDICATE + 1)
        hi = _expr(parts[-1], depth, _PREDICATE + 1)
        lower = _apply(">=", x, lo, parts[-3])
        upper = _apply("<=", x, hi, parts[-1])
        match = _apply("and", lower, upper, parts[-1])
        return int(not match) if negative and match is not None else match
    _check(node.type == "binary_expression" and len(parts) == 3)
    left, token, right = parts
    op = " ".join(token.text.decode().lower().split())
    if op in ("in", "not in"):
        _check(_PREDICATE >= minimum and right.type == "list")
        x = _expr(left, depth, _PREDICATE)
        values = _values(right.children, depth)
        if values and (x is None or (x not in values and None in values)):
            return None
        return int((x in values) == (op == "in"))
    _check(op in _RANK and op != "not" and _RANK[op] >= minimum)
    a = _expr(left, depth, _RANK[op])
    b = _expr(right, depth, _RANK[op] + 1)
    return _apply(op, a, b, right)


def describe(flow, file, node, unit, *, contract):
    ev = flow.ev
    root = ev.root_of(file)
    _check(unit.lang == ev.language_of(file) == "sql" and root and unit.node == root)
    if root.has_error:
        raise InvalidSource("SQL parse error")
    source = ev._data[file]
    _budget(len(source) <= 8192 and root.descendant_count <= 512)
    _check(not _BAD.search(source))
    stack = [root]
    while stack:
        current = stack.pop()
        for child in current.children:
            start = child.start_byte
            _check(not (start and source[start-1:start].isalpha() and source[start:start+1].isalpha()))
            stack.append(child)
    _check(root.type == "program" and root.child_count in (1, 2)
           and (root.child_count == 1 or root.child(1).type == ";"))
    stmt = root.child(0)
    _check(stmt.type == "statement" and stmt.child_count == 1)
    select = stmt.child(0)
    _check(select.type == "select" and select.child_count == 2 and select.child(0).type == "keyword_select")
    columns = select.child(1)
    _check(columns.type == "select_expression" and columns.child_count == 1)
    projection = _term(columns.child(0))
    if (node not in (root, stmt, select) and node.byte_range != projection.byte_range
            or ev.exact_node(file, *node.byte_range) != node):
        raise InvalidInput("select the outer projection or statement")
    value = _expr(projection)
    sites = (("statement", stmt), ("projection", projection))
    return dict(complete=True, reasons=[], rowCount=1, filterTruth="absent",
                kind="null" if value is None else "integer", value=value,
                assumptions=dict(contract),
                evidence=[dict(file=file, role=role, **position(site)) for role, site in sites])
