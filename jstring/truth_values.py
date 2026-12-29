"""Small closed primitives for a single expression truth path.

No string or object conversion protocol is invoked. A language exception is
different from an unsupported operand. Only the former can prune a path.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, auto
import math
import operator
import re
import sys

from .guard_values import UNDEFINED, bounded, expect, js_type, operation
from .scalar import _JS, scalar

_ORDER = {"<": operator.lt, "<=": operator.le, ">": operator.gt, ">=": operator.ge}
_EQ = {"==", "===", "!=", "!=="}
_ARITHMETIC = {"+": operator.add, "-": operator.sub, "*": operator.mul}
_NULLS = (None, UNDEFINED)
_DECIMAL = re.compile(r"[+-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]{1,3})?")
_BINARY64 = (sys.float_info.radix, sys.float_info.mant_dig, sys.float_info.max_exp) == (2, 53, 1024)

# Standard ordinary Object.prototype, including Annex B accessors. Access to
# these members may observe inherited data. We do not model such a lookup.
_INHERITED = frozenset({
    "constructor", "hasOwnProperty", "isPrototypeOf", "propertyIsEnumerable", "toLocaleString",
    "toString", "valueOf", "__proto__", "__defineGetter__", "__defineSetter__",
    "__lookupGetter__", "__lookupSetter__",
})


class Abrupt(Exception):
    """No normal result for the current valuation."""


class Abstract(Enum):
    TRUTHY = auto()
    FALSY = auto()
    NULLISH = auto()
    TYPE_NAME = auto()
    NONEMPTY_TEXT = auto()


OPEN = (Abstract.TRUTHY, Abstract.FALSY, Abstract.NULLISH)


@dataclass(frozen=True, slots=True)
class Big:
    value: int


@dataclass(frozen=True, slots=True)
class Object:
    """Fresh creation, no reference equality or implicit conversion."""
    kind: str
    populated: bool = True
    contents: tuple = ()
    origin: object = None


def _big(n):
    expect(n.bit_length() <= 256, "BigInt budget exceeded")
    return Big(n)


def truth(x, lang):
    if isinstance(x, Abstract):
        return x in (Abstract.TRUTHY, Abstract.TYPE_NAME, Abstract.NONEMPTY_TEXT)
    if isinstance(x, Object):
        return lang in _JS or x.populated
    if isinstance(x, Big):
        return x.value != 0
    if type(x) is float and math.isnan(x):
        return lang == "python"
    return x is not UNDEFINED and bool(x)


def typeof(x):
    if x in OPEN:
        return Abstract.TYPE_NAME
    if isinstance(x, Big):
        return "bigint"
    if isinstance(x, Object):
        return "function" if x.kind == "function" else "object"
    if x in (Abstract.TYPE_NAME, Abstract.NONEMPTY_TEXT):
        return "string"
    return js_type(x)


def literal(node, lang):
    if lang == "python" and node.type == "float" and node.end_byte - node.start_byte <= 80:
        source = node.text.decode()
        if _BINARY64 and _DECIMAL.fullmatch(source):
            return float(source)
    if lang in _JS and node.type == "number" and node.end_byte - node.start_byte <= 80:
        text = node.text
        if re.fullmatch(rb"(?:0|[1-9][0-9]*|0[xX][0-9a-fA-F]+|0[oO][0-7]+|0[bB][01]+)n", text):
            return _big(int(text[:-1], 0))
        if _BINARY64 and _DECIMAL.fullmatch(text.decode()) and not re.match(rb"0\d", text):
            return float(text)
    if lang == "python" and node.type == "string" and node.end_byte - node.start_byte <= 1026:
        raw = node.text
        if raw[:1].lower() == b"b":
            expect(len(raw) >= 3 and raw.isascii() and raw[1] in b"'\"" and raw[-1] == raw[1]
                   and raw[1] not in raw[2:-1] and b"\\" not in raw and b"\n" not in raw and b"\r" not in raw,
                   "unsupported bytes literal")
            return raw[2:-1]
    token = scalar(node, lang)
    expect(token["complete"] and token["kind"] in {"integer", "float", "boolean", "null", "string"},
           "unsupported truth literal")
    x = token["value"]
    if lang in _JS and type(x) in {int, float}:
        expect(_BINARY64, "unsupported numeric host")
        return float(x)
    return x if type(x) is float else bounded(x, lang)


def _number(x):
    # ECMAScript ToNumber for ordinary primitives. Decline ambiguous strings,
    # including locale-dependent or unmodeled whitespace and large exponents.
    expect(_BINARY64, "unsupported numeric host")
    if x is UNDEFINED:
        return math.nan
    if x is None:
        return 0.0
    if type(x) is str:
        s = x.strip(" \t\r\n\v\f")
        if not s:
            return 0.0
        expect(len(s) <= 80 and _DECIMAL.fullmatch(s), "unproven numeric string")
        return float(s)
    expect(type(x) in {bool, float, int}, "unproven numeric conversion")
    return float(x)


def unary(op, x, lang):
    if op in {"not", "!"}:
        return not truth(x, lang)
    if lang in _JS and op == "void":
        return UNDEFINED
    if lang in _JS and op == "typeof":
        return typeof(x)
    expect(op in {"+", "-"}, "unsupported truth operator")
    if isinstance(x, Big):
        if op == "+":
            raise Abrupt
        return _big(-x.value)
    if lang in _JS:
        v = _number(x)
    else:
        expect(type(x) in {bool, int, float}, "unproven unary operand")
        v = int(x) if type(x) is bool else x
    return v if op == "+" else -v


def _equality(op, a, b):
    if isinstance(a, Object) and isinstance(b, Object):
        expect(a.origin is not None and b.origin is not None, "unproven object identity")
        same = a.origin == b.origin
    elif typeof(a) == typeof(b):
        same = a == b
    elif op in {"===", "!=="}:
        same = False
    elif a in _NULLS or b in _NULLS:
        same = a in _NULLS and b in _NULLS
    elif isinstance(a, Big) or isinstance(b, Big):
        n, other = (a.value, b) if isinstance(a, Big) else (b.value, a)
        expect(type(other) in {bool, float}, "unproven BigInt comparison")
        same = n == other
    else:
        same = _number(a) == _number(b)
    return same == (op in {"==", "==="})


def _big_op(op, a, b):
    if op in _ARITHMETIC:
        return _big(_ARITHMETIC[op](a, b))
    expect(op in {"/", "%"}, "unsupported BigInt operator")
    if not b:
        raise Abrupt
    q = abs(a) // abs(b)
    if (a < 0) != (b < 0):
        q = -q
    return _big(q if op == "/" else a - q * b)


def _ieee(op, a, b):
    if op in _ARITHMETIC:
        return _ARITHMETIC[op](a, b)
    if op == "%":
        if not b or not math.isfinite(a) or math.isnan(b):
            return math.nan
        return math.fmod(a, b)
    expect(op == "/", "unsupported Number operator")
    if not b:
        if not a or math.isnan(a):
            return math.nan
        return math.copysign(math.inf, a * math.copysign(1.0, b))
    return a / b


def _javascript(op, a, b):
    if op in _EQ:
        return _equality(op, a, b)
    if op in _ORDER:
        if type(a) is type(b) is str:
            return _ORDER[op](a.encode("utf-16-be"), b.encode("utf-16-be"))
        expect(not (isinstance(a, Big) and type(b) is str or isinstance(b, Big) and type(a) is str),
               "unproven BigInt ordering")
        return _ORDER[op](a.value if isinstance(a, Big) else _number(a),
                          b.value if isinstance(b, Big) else _number(b))
    if op == "+" and (type(a) is str or type(b) is str):
        expect(type(a) is type(b) is str and len(a) + len(b) <= 1024, "unproven string concatenation")
        return a + b
    if isinstance(a, Big) or isinstance(b, Big):
        if isinstance(a, Big) and isinstance(b, Big):
            return _big_op(op, a.value, b.value)
        expect(op in {"+", "-", "*", "/", "%"} and not isinstance(a, Object) and not isinstance(b, Object),
               "unproven BigInt operation")
        raise Abrupt
    return _ieee(op, _number(a), _number(b))


def _python(op, a, b):
    if op in {"is", "is not"} and isinstance(a, Object) and isinstance(b, Object):
        fresh = {"list", "dictionary", "set", "function"}
        expect(a.kind in fresh and b.kind in fresh and a.origin is not None and b.origin is not None,
               "unproven Python reference identity")
        return (a.origin == b.origin) == (op == "is")
    if op in {"in", "not in"}:
        if type(a) is type(b) and type(a) in {bytes, str}:
            present = a in b
        else:
            expect(isinstance(b, Object) and b.kind in {"list", "tuple", "dictionary", "set"},
                   "unsupported membership test")
            if b.kind in {"dictionary", "set"}:
                expect(type(a) in {bytes, str, bool, float, int, type(None)}, "unproven hashability")
            elements = (k for k, _ in b.contents) if b.kind == "dictionary" else iter(b.contents)
            present = False
            for x in elements:
                expect(not isinstance(x, (Object, Abstract)) and not isinstance(a, Object),
                       "unproven membership equality")
                expect(not (type(a) is float and math.isnan(a) and type(x) is float and math.isnan(x)),
                       "unproven NaN identity in container")
                if x == a:
                    present = True
                    break
        return present == (op == "in")
    if op in {"==", "!="} and (isinstance(a, Object) or isinstance(b, Object)):
        if not (isinstance(a, Object) and isinstance(b, Object)) or a.kind != b.kind or a.kind == "function":
            return op == "!="
        expect(not (a.populated and b.populated), "unproven collection equality")
        return (a.populated == b.populated) == (op == "==")
    if op in {"is", "is not"} and (a is None or b is None):
        return (a is b) == (op == "is")
    expect(not isinstance(a, Object) and not isinstance(b, Object), "unproven object operation")
    if type(a) is type(b) and type(a) in {bytes, str}:
        if op in _ORDER:
            return _ORDER[op](a, b)
        if op == "+":
            expect(len(a) + len(b) <= 1024, "literal concatenation limit exceeded")
            return a + b
    if type(a) in {int, bool, float} and type(b) in {int, bool, float}:
        if op in {"/", "//", "%"} and not b:
            raise Abrupt
        if op == "/" or float in {type(a), type(b)}:
            expect(_BINARY64, "unsupported numeric host")
            if op in _ORDER:
                return _ORDER[op](a, b)
            if op == "==" or op == "!=":
                return (a == b) == (op == "==")
            if op in _ARITHMETIC:
                return _ARITHMETIC[op](a, b)
            if op in {"/", "//", "%"}:
                return {"/": operator.truediv, "//": operator.floordiv, "%": operator.mod}[op](a, b)
    return operation(op, a, b, "python")


def _set_operation(op, a, b, origin):
    # Only builtin, non-overloaded elements. Never delegate comparisons,
    # hashing or conversions to code selected by the input.
    expect(all(type(v) in {int, str, bool, bytes, type(None)} for v in (*a.contents, *b.contents)),
           "unproven set elements")
    left, right = set(a.contents), set(b.contents)
    if op in {"==", "!="}:
        return (left == right) == (op == "==")
    if op in _ORDER:
        return _ORDER[op](left, right)
    operation = {"&": operator.and_, "|": operator.or_, "^": operator.xor, "-": operator.sub}.get(op)
    expect(operation, "unproven set operator")
    values = operation(left, right)
    expect(len(values) <= 64, "set size limit exceeded")
    # No iteration order is observable through this domain.
    return Object("set", bool(values), tuple(values), origin)


def combine(op, a, b, lang, *, origin=None):
    if (lang == "python" and isinstance(a, Object) and isinstance(b, Object)
            and a.kind == b.kind == "set" and op not in {"is", "is not"}):
        return _set_operation(op, a, b, origin)
    if lang == "python" and op in {"in", "not in"} and isinstance(b, Object):
        if b.kind in {"list", "tuple"} and not b.contents:
            return op == "not in"
    expect(not isinstance(a, Abstract) and not isinstance(b, Abstract), "unproven operand type")
    return _python(op, a, b) if lang == "python" else _javascript(op, a, b)


def own_property(base, key):
    """Return existence and value separately. An own value may itself be undefined."""
    expect(isinstance(base, Object) and base.kind in {"array", "object"},
           "unproven object receiver")
    if base.kind == "object":
        for k, v in reversed(base.contents):
            if k == key:
                return True, v
        expect(key not in _INHERITED, "inherited property not modeled")
    elif key == "length":
        return True, float(len(base.contents))
    else:
        expect(len(key) <= 9 and key.isascii() and key.isdecimal() and str(int(key)) == key,
               "unproven sequence property")
        if int(key) < len(base.contents):
            return True, base.contents[int(key)]
    return False, UNDEFINED
