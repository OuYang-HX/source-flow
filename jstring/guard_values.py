"""Exact scalar operations used in finite, source-only path queries.

Integer bounds are intentionally narrower than language maxima. In dynamic
languages a fraction denotes a small, exactly representable binary value.
Only operations insensitive to the sign of zero are admitted. No conversions
of objects, untrusted text, NaNs or infinities enter the domain.
"""
from __future__ import annotations

from fractions import Fraction
from operator import add, eq, ge, gt, le, lt, mul, ne, sub

from .scalar import _JS

DYNAMIC = _JS | {"python"}
UNDEFINED = object()
_COERCING = DYNAMIC | {"c", "cpp"}
_ARITH = {"+": add, "-": sub, "*": mul}
_ORDER = {"<": lt, "<=": le, ">": gt, ">=": ge}
_EQUAL = {"==": eq, "===": eq, "!=": ne, "!==": ne}


def expect(ok, message):
    if not ok:
        raise ValueError(message)


def bounded(x, lang):
    if type(x) is bool:
        return x
    if isinstance(x, Fraction) and lang in DYNAMIC:
        if x.denominator == 1:
            return bounded(x.numerator, lang)
        expect(abs(x.numerator).bit_length() <= 53 and abs(x) < (1 << 31)
               and x.denominator <= (1 << 53) and not (x.denominator & (x.denominator - 1)),
               "non-exact binary fraction")
        return x
    bits = 16 if lang in {"c", "cpp"} else 8 if lang == "rust" else 32
    expect(type(x) is int and -(1 << (bits - 1)) < x < (1 << (bits - 1)),
           "non-integer or unproven arithmetic width")
    return x


def boolean(value, lang):
    expect(type(value) is bool or lang in _COERCING, "expected a Boolean test")
    return value is not UNDEFINED and bool(value)


def to_number(value, lang):
    if type(value) is bool and lang in _COERCING:
        return int(value)
    expect(type(value) in {int, Fraction}, "unsupported numeric conversion")
    return value


def operation(op, left, right, lang):
    if op in _EQUAL:
        if left is UNDEFINED or right is UNDEFINED:
            # ECMAScript abstract equality also equates undefined with null.
            # Null is outside this finite domain.
            expect(lang in _JS, "unsupported implicit initial value")
            return _EQUAL[op](left, right)
        if type(left) is type(right):
            return _EQUAL[op](left, right)
        if lang in _JS and op in {"===", "!=="} and bool in {type(left), type(right)}:
            return op == "!=="
    left, right = to_number(left, lang), to_number(right, lang)
    if op in _EQUAL:
        return _EQUAL[op](left, right)
    if op in _ORDER:
        return _ORDER[op](left, right)
    if op in _ARITH:
        result = _ARITH[op](left, right)
        # An unsuffixed Rust subtraction can be forced to an unsigned
        # type by a later use (including the enclosing return type).
        expect(not (lang == "rust" and min(left, right) >= 0 and result < 0),
               "unproven signed subtraction")
        return bounded(result, lang)
    if op in {"/", "//", "%"}:
        expect(right != 0, "possible zero denominator")
        if op == "/" and lang in DYNAMIC:
            return bounded(Fraction(left, right), lang)
        expect(type(left) is int and type(right) is int, "unsupported fractional remainder")
        if lang == "python":
            return bounded(left % right if op == "%" else left // right, lang)
        q = abs(left) // abs(right)
        if (left < 0) != (right < 0):
            q = -q
        return bounded(left - q * right if op == "%" else q, lang)
    raise ValueError("unsupported condition operator")
