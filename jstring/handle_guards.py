"""Decompose a single braced drawing-handle branch without evaluating its arms."""

from .guarded_events import _ECMA, _check, _name
from .model import children
from .predicates import parts
from .ticket_returns import _binding


_BRANCH = "expected an ordinary if with block arms and no initializer"
_TEST = "expected one scalar formal compared directly with zero"
_BLOCK = {"java": "block", "python": "block", "rust": "block", "go": "block",
          "c": "compound_statement", "cpp": "compound_statement",
          **dict.fromkeys(_ECMA, "statement_block")}
_ZERO = {"java": "decimal_integer_literal", "python": "integer", "rust": "integer_literal",
         "go": "int_literal", "c": "number_literal", "cpp": "number_literal",
         **dict.fromkeys(_ECMA, "number")}


def _unwrap(node):
    for _ in range(32):
        if node.type not in {"parenthesized_expression", "condition_clause"}:
            return node
        tokens = parts(node)
        _check(len(tokens) == 3 and tokens[0].type == "(" and tokens[2].type == ")", _TEST)
        node = tokens[1]
    _check(False, "handle condition nesting limit exceeded")


def _comparison(condition, lang, params):
    node = _unwrap(condition)
    _check(node.type == ("comparison_operator" if lang == "python" else "binary_expression"), _TEST)
    tokens = parts(node)
    _check(len(tokens) == 3, _TEST)
    left, op, right = tokens
    _check(op.type in {"==", "!="} or lang in _ECMA and op.type in {"===", "!=="}, _TEST)
    _check(op.text == op.type.encode(), _TEST)
    left, right = _unwrap(left), _unwrap(right)
    if right.type == "identifier":
        left, right = right, left
    _check(right.type == _ZERO[lang] and right.text == b"0", _TEST)
    name = _name(left)
    _binding(name, lang)
    _check(params.count(name) == 1, _TEST)
    return params.index(name), op.type in {"==", "==="}


def _block(node, lang, colon=None, *, bare_return=False, value_return=False, loop_control=False):
    if loop_control and node.type in ("break_statement","continue_statement"):
        return (node,)
    if node.type=="return_statement" and (value_return or bare_return and not children(node)):
        return (node,)
    _check(node.type == _BLOCK[lang], _BRANCH)
    rows = children(node)
    if lang == "python":
        _check(rows and rows[0].start_point.row > colon.end_point.row, _BRANCH)
    else:
        tokens = parts(node)
        _check(len(tokens) >= 2 and tokens[0].type == "{" and tokens[-1].type == "}", _BRANCH)
    if lang == "go" and rows:
        _check(len(rows) == 1 and rows[0].type == "statement_list", _BRANCH)
        rows = children(rows[0])
    return tuple(rows)


def split(stmt, lang, params, *, boolean=False, classify=None, bare_return=False, value_return=False, loop_control=False):
    """Return (formal index, equality, true statements, false statements) or None."""
    if lang == "rust" and stmt.type == "expression_statement":
        wrapper = parts(stmt)
        if not wrapper or wrapper[0].type != "if_expression":
            return None
        _check(not stmt.has_error and (len(wrapper) == 1 or
               len(wrapper) == 2 and wrapper[1].type == ";"), _BRANCH)
        stmt = wrapper[0]
    if stmt.type not in {"if_statement", "if_expression"}:
        return None
    _check(lang in _BLOCK and not stmt.has_error
           and (stmt.type == "if_expression") == (lang == "rust"), _BRANCH)
    condition = stmt.child_by_field_name("condition")
    yes = stmt.child_by_field_name("consequence")
    no = stmt.child_by_field_name("alternative")
    tokens = parts(stmt)
    _check(condition and yes and tokens and tokens[0].type == "if"
           and not stmt.child_by_field_name("initializer"), _BRANCH)
    py = lang == "python"
    if py:
        _check(len(tokens) >= 4 and tokens[2].type == ":", _BRANCH)
    prefix = [tokens[0], condition] + ([tokens[2]] if py else []) + [yes]
    _check(tokens[:len(prefix)] == prefix, _BRANCH)
    rest = tokens[len(prefix):]
    if classify is not None:
        index, equal = classify(_unwrap(condition)), True
    elif boolean:
        key = _name(_unwrap(condition))
        _check(params.count(key) == 1, "expected a declared flag")
        index, equal = params.index(key), True
    else:
        index, equal = _comparison(condition, lang, params)
    first = _block(yes, lang, tokens[2] if py else None,bare_return=bare_return,value_return=value_return,loop_control=loop_control)
    if no is None:
        _check(not rest, _BRANCH)
        return index, equal, first, ()
    if no.type == "else_clause":
        _check(rest == [no], _BRANCH)
        rest = parts(no)
    _check(len(rest) == (3 if py else 2) and rest[0].type == "else"
           and (not py or rest[1].type == ":"), _BRANCH)
    return index, equal, first, _block(rest[-1], lang, rest[1] if py else None,bare_return=bare_return,value_return=value_return,loop_control=loop_control)
