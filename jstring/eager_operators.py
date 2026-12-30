"""Recognize primitive non-short-circuit operands without evaluating values."""

from .argument_returns import _actual
from .decision_errors import Exhausted, Unsupported
from .scalar import _parts

_BINARY = frozenset({"-", "*", "/", "%", "<<", ">>", "&", "|", "^"})
_UNSIGNED_SHIFT = {"java", "javascript", "typescript", "tsx", "arkts"}
_UNARY = {"unary_expression", "unary_operator"}
_SHAPE = "expected a primitive arithmetic or bitwise expression"


def operation(node, lang):
    """Return the whitelist token and *all* data operands in source order."""
    if node.type in {"binary_operator", "binary_expression"}:
        tokens = _parts(node)
        if len(tokens) == 3:
            left, op, right = tokens
            key = op.type
            if (key in _BINARY or key == "+" or key == ">>>" and lang in _UNSIGNED_SHIFT
                    or key == "&^" and lang == "go" or key == "//" and lang == "python"):
                return key, (left, right)
    elif node.type in _UNARY:
        tokens = _parts(node)
        if len(tokens) == 2:
            op, value = tokens
            key = op.type
            if (key == "-" or key == "+" and lang != "rust"
                    or key == "~" and lang not in {"go", "rust"}
                    or key == "^" and lang == "go" or key == "!" and lang == "rust"):
                return key, (value,)
    raise Unsupported(_SHAPE)


def validate_actual(query, unit, node, depth=0):
    """Validate ignored operands too. They may not hide writes or calls."""
    if depth > 32:
        raise Exhausted("arithmetic argument nesting limit exceeded")
    query.spend()
    if node.type == "parenthesized_expression":
        parts = _parts(node)
        if len(parts) != 3 or parts[0].type != "(" or parts[-1].type != ")":
            raise Unsupported(_SHAPE)
        items = (parts[1],)
    elif node.type in _UNARY or node.type in {"binary_expression", "binary_operator"}:
        _, items = operation(node, unit.lang)
    else:
        return _actual(query, unit, node)
    for child in items:
        validate_actual(query, unit, child, depth + 1)
