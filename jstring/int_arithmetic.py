"""Typed 8/16/32-bit arithmetic, with explicit conversions and no invented results."""
from typing import NamedTuple

from .arguments import _at
from .decision_errors import Exhausted, Unsupported

ABI = "c8-s16-i32"
EVENTS = ("wrap-add", "wrap-sub", "negative-to-unsigned", "unsigned-to-signed", "narrowing", "shift-count")
LIMIT = 256
WIDTH = {sign + str(width): width for width in (8, 16, 32) for sign in "iu"}
BOUNDS = {t: (-(1 << (w - 1)), (1 << (w - 1)) - 1) if t[0] == "i"
          else (0, (1 << w) - 1) for t, w in WIDTH.items()}
OPS = {"literal": 0, "convert": 1, "negate": 1, "+": 2, "-": 2, "*": 2, "<<": 2, ">>": 2}


class Value(NamedTuple):
    number: int | None
    kind: str
    step: int


def _band(number, bounds):
    lo, hi = bounds
    return "below" if number < lo else "above" if number > hi else "within"


def event_mask(steps, i):
    """One conversion may both narrow and change signedness."""
    step = steps[i]
    op, kind, band = step["op"], step["type"], step["band"]
    if band == "within":
        return ()
    if op == "convert":
        source = steps[step["sources"][0]]["type"]
        events = []
        if source[0] == "i" and kind[0] == "u" and band == "below":
            events.append("negative-to-unsigned")
        if source[0] == "u" and kind[0] == "i" and band == "above":
            events.append("unsigned-to-signed")
        if WIDTH[kind] < WIDTH[source]:
            events.append("narrowing")
        return tuple(events)
    if op in ("<<", ">>"):
        return ("shift-count",)
    if kind == "u32":
        if op == "+" and band == "above":
            return ("wrap-add",)
        if op == "-" and band == "below":
            return ("wrap-sub",)
    return ()


class Arithmetic:
    def __init__(self, file):
        self.file = file
        self.history = []

    def step(self, node, op, kind, number, band, *args):
        if len(self.history) >= LIMIT:
            raise Exhausted("integer evidence budget exceeded")
        self.history.append(dict(op=op, type=kind, band=band, site=_at(self.file, node),
                                 sources=[v.step for v in args]))
        return Value(number, kind, len(self.history) - 1)

    def literal(self, node, number, kind):
        if _band(number, BOUNDS[kind]) != "within":
            raise Unsupported("integer literal requires a wider type")
        return self.step(node, "literal", kind, number, "within")

    def convert(self, node, value, kind, *, terminal=False):
        if value.kind == kind:
            return value
        number = value.number
        band = _band(number, BOUNDS[kind])
        if band != "within":
            if kind[0] == "u":
                number %= 1 << WIDTH[kind]
            elif terminal:
                # The question is about the input to this conversion. The
                # result would depend on language version or implementation.
                number = None
            else:
                raise Unsupported("no portable value for out-of-range signed conversion")
        return self.step(node, "convert", kind, number, band, value)

    def promote(self, node, value):
        # All supported lower-rank types fit into a signed 32-bit int.
        return self.convert(node, value, "i32") if WIDTH[value.kind] < 32 else value

    def arithmetic(self, node, op, value, *args):
        kind = args[0].kind
        band = _band(value, BOUNDS[kind])
        if band != "within":
            if kind != "u32":
                raise Unsupported("signed arithmetic exceeds the declared range")
            value %= 1 << 32
        return self.step(node, op, kind, value, band, *args)

    def unary(self, node, op, arg):
        value = self.promote(node, arg)
        if op == "+":
            return value
        if op != "-":
            raise Unsupported("unsupported unary operator")
        return self.arithmetic(node, "negate", -value.number, value)

    def binary(self, node, op, left, right, *, terminal=False):
        a, b = self.promote(node, left), self.promote(node, right)
        if op in ("<<", ">>"):
            # Shift operands are promoted independently. Never evaluate a
            # source shift outside the width of the promoted left operand.
            band = _band(b.number, (0, WIDTH[a.kind] - 1))
            if band != "within":
                if not terminal:
                    raise Unsupported("cannot use the result of an invalid shift")
                value = None
            else:
                if a.number < 0:
                    raise Unsupported("signed shift of a negative value")
                value = a.number << b.number if op == "<<" else a.number >> b.number
                if a.kind == "u32":
                    value %= 1 << 32
                elif value > BOUNDS[a.kind][1]:
                    raise Unsupported("shift result outside the portable signed range")
            return self.step(node, op, a.kind, value, band, a, b)
        if a.kind != b.kind:
            a, b = self.convert(node, a, "u32"), self.convert(node, b, "u32")
        if op == "+":
            value = a.number + b.number
        elif op == "-":
            value = a.number - b.number
        elif op == "*":
            value = a.number * b.number
        else:
            raise Unsupported("unsupported integer operation")
        return self.arithmetic(node, op, value, a, b)
