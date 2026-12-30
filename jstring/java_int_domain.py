"""Java int and boolean operations on exact primitive values."""
import operator
import re

from .decision_errors import Exhausted
from .guard_values import expect

__all__ = ["literal", "unary", "binary"]

_MIN = -(1 << 31)
_MASK = (1 << 32) - 1
_LITERALS = {
    "decimal_integer_literal": (10, rb"0|[1-9](?:_*[0-9])*"),
    "hex_integer_literal": (16, rb"0[xX][a-fA-F0-9](?:_*[a-fA-F0-9])*"),
    "octal_integer_literal": (8, rb"0(?:_*[0-7])+"),
    "binary_integer_literal": (2, rb"0[bB][01](?:_*[01])*"),
}
_SHARED = {"&": operator.and_, "|": operator.or_, "^": operator.xor,
           "==": operator.eq, "!=": operator.ne}
_ORDER = {"<": operator.lt, "<=": operator.le, ">": operator.gt, ">=": operator.ge}
_ARITH = {"+": operator.add, "-": operator.sub, "*": operator.mul}


def _wrap(value):
    return ((value - _MIN) & _MASK) + _MIN


def _check(value):
    expect(type(value) is bool or type(value) is int and _MIN <= value < -_MIN,
           "expected Java boolean or int")


def literal(kind: str, raw: bytes, *, negative_operand=False) -> int:
    """The exceptional decimal magnitude is represented by its low 32 bits."""
    expect(type(raw) is bytes, "expected literal bytes")
    if len(raw) > 128:
        raise Exhausted("Java integer literal exceeds 128 bytes")
    expect(type(kind) is str and kind in _LITERALS and type(negative_operand) is bool,
           "invalid Java integer literal context")
    base, pattern = _LITERALS[kind]
    expect(re.fullmatch(pattern, raw) is not None, "invalid Java int syntax")
    magnitude = int(raw.replace(b"_", b""), base)
    if base == 10:
        expect(magnitude < -_MIN or (negative_operand and magnitude == -_MIN),
               "decimal literal exceeds Java int range")
    else:
        expect(magnitude <= _MASK, "literal exceeds 32 bits")
    return _wrap(magnitude)


def unary(op: str, value):
    _check(value)
    expect(type(op) is str, "invalid unary operator")
    if type(value) is bool:
        expect(op == "!", "expected boolean negation")
        return not value
    expect(op in ("+", "-", "~"), "invalid int unary operator")
    if op == "-":
        return _wrap(-value)
    return ~value if op == "~" else value


def binary(op: str, left, right):
    _check(left)
    _check(right)
    expect(type(op) is str and type(left) is type(right), "invalid binary operation")
    if op in _SHARED:
        return _SHARED[op](left, right)
    expect(type(left) is int, "expected Java int operands")
    if op in _ORDER:
        return _ORDER[op](left, right)
    if op in _ARITH:
        return _wrap(_ARITH[op](left, right))
    if op in ("/", "%"):
        expect(right != 0, "integer division by zero")
        quotient = abs(left) // abs(right)
        if (left < 0) != (right < 0):
            quotient = -quotient
        # Compute the remainder before wrapping MIN_VALUE / -1.
        return _wrap(quotient) if op == "/" else left - quotient * right
    expect(op in ("<<", ">>", ">>>"), "unsupported Java int operator")
    distance = right & 31
    if op == "<<":
        return _wrap(left << distance)
    if op == ">>>":
        return _wrap((left & _MASK) >> distance)
    return left >> distance
