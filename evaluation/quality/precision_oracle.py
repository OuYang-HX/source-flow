"""Independent round-to-nearest, ties-to-even checks for finite drawing arithmetic."""

from decimal import Decimal
from fractions import Fraction
import operator
import struct


_OPS = {"+": operator.add, "-": operator.sub, "*": operator.mul, "/": operator.truediv}


def _sign(value):
    return (value > 0) - (value < 0)


def compare(expr, bits, tolerance):
    """Return a strict error-threshold decision and a postorder rounding trace."""
    if bits not in (32, 64):
        raise ValueError("expected binary32 or binary64")
    fmt = struct.Struct(">f" if bits == 32 else ">d")
    limit = Fraction(Decimal(tolerance))
    trace = []

    def store(candidate, exact):
        # Increasing positive encodings give adjacent magnitudes. Reflection
        # preserves midpoint ownership, including ties on either side of zero.
        value, = fmt.unpack(fmt.pack(candidate))
        code = int.from_bytes(fmt.pack(abs(value)), "big")

        def magnitude(index):
            number, = fmt.unpack(index.to_bytes(fmt.size, "big"))
            return Fraction.from_float(number)

        center = Fraction.from_float(abs(value))
        previous = magnitude(code - 1) if code else -magnitude(1)
        following = magnitude(code + 1)
        twice = 2 * (-exact if value < 0 else exact)
        lower, upper = previous + center, center + following
        if not lower <= twice <= upper or (code & 1 and twice in (lower, upper)):
            raise ValueError(f"binary{bits} candidate fails exact nearest-even check")
        return value

    def visit(node):
        if isinstance(node, str):
            op = "literal"
            mathematical = local = Fraction(Decimal(node))
            candidate = float(node)
        elif isinstance(node, tuple) and len(node) == 2 and node[0] == "copy":
            op = "copy"
            mathematical, candidate = visit(node[1])
            local = Fraction.from_float(candidate)
        elif isinstance(node, tuple) and len(node) == 3:
            name, left, right = node
            op = {"mix": "+", "fade": "*"}.get(name, name)
            if op not in _OPS:
                raise ValueError("unknown drawing operation")
            apply = _OPS[op]
            a, x = visit(left)
            b, y = visit(right)
            mathematical = apply(a, b)
            local = apply(Fraction.from_float(x), Fraction.from_float(y))
            candidate = apply(x, y)
        else:
            raise ValueError("invalid drawing expression")

        value = store(candidate, local)
        stored = Fraction.from_float(value)
        trace.append(dict(op=op, rounding=_sign(stored - local), error=_sign(stored - mathematical)))
        return mathematical, value

    mathematical, value = visit(expr)
    return abs(Fraction.from_float(value) - mathematical) > limit, trace
