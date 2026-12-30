"""Exact Boolean and SQL truth tables represented by integer bit sets."""
from .decision_errors import Exhausted, Unsupported, is_strict
from .sql_predicate import _Truth


def _axes(radices, size):
    stride = size
    for radix in radices:
        stride //= radix
        # Repeat the first (False) block by doubling, then trim the last copy.
        width = stride * radix
        first = (1 << stride) - 1
        while width < size:
            first |= first << width
            width *= 2
        first &= (1 << size) - 1
        yield stride, _Truth(first << stride, first)


def _literal(value):
    if value is not None and type(value) is not bool:
        raise ValueError("invalid boolean literal")
    return value


def _evaluate(formula, columns, full):
    remaining = 512

    def visit(node, depth):
        nonlocal remaining
        remaining -= 1
        if remaining < 0 or depth > 256:
            raise (Exhausted if is_strict() else ValueError)("boolean formula limit")
        if type(node) is not tuple or len(node) not in (2, 3) or type(node[0]) is not str:
            raise ValueError("invalid boolean formula")
        op, arg = node[:2]
        if len(node) == 2:
            if op == "input":
                if type(arg) is not int or not 0 <= arg < len(columns):
                    raise ValueError("invalid boolean input")
                return columns[arg]
            if op == "constant":
                _literal(arg)
                return _Truth(full if arg is True else 0, full if arg is False else 0)
            if op == "not":
                return ~visit(arg, depth + 1)
        elif op in ("is", "and", "or", "eq", "ne"):
            left = visit(arg, depth + 1)
            if op == "is":
                target = _literal(node[2])
                yes = (full ^ (left.yes | left.no) if target is None
                       else left.yes if target else left.no)
                return _Truth(yes, full ^ yes)
            right = visit(node[2], depth + 1)
            if op == "and":
                return left & right
            if op == "or":
                return left | right
            equal = _Truth((left.yes & right.yes) | (left.no & right.no),
                           (left.yes & right.no) | (left.no & right.yes))
            return equal if op == "eq" else ~equal
        raise (Unsupported if is_strict() else ValueError)("unsupported boolean formula")

    return visit(formula, 0)


def _domain(nullable):
    if (type(nullable) is not tuple or not 1 <= len(nullable) <= 16
            or any(type(flag) is not bool for flag in nullable)):
        raise ValueError("invalid boolean domain")
    radices = tuple(3 if flag else 2 for flag in nullable)
    size = 1
    for radix in radices:
        size *= radix
    if size > 65536:
        raise (Exhausted if is_strict() else ValueError)("boolean domain limit")

    full = (1 << size) - 1
    strides, columns = zip(*_axes(radices, size))
    return radices, strides, columns, full


def _witness(mask, strides, radices):
    if not mask:
        return None
    row = (mask & -mask).bit_length() - 1
    return [(False, True, None)[row // s % r] for s, r in zip(strides, radices)]


def solve(formula, nullable: tuple[bool, ...]) -> dict:
    """Use mixed-radix row numbers, with the last input varying fastest."""
    return _solution(formula, nullable)[0]


def _solution(formula, nullable):
    radices, strides, columns, full = _domain(nullable)
    result = _evaluate(formula, columns, full)
    masks = {"true": result.yes, "false": result.no, "null": full ^ (result.yes | result.no)}

    # Align every alternative with its False row. A change in either truth
    # bit detects all transitions, including those to or from UNKNOWN.
    essential = []
    for i, (stride, radix, column) in enumerate(zip(strides, radices, columns)):
        if any(column.no & (bits ^ (bits >> (k * stride)))
               for k in range(1, radix) for bits in (result.yes, result.no)):
            essential.append(i)
    return {
        "verdict": next(("always-" + key for key, mask in masks.items() if mask == full), "mixed"),
        "counts": {key: mask.bit_count() for key, mask in masks.items()},
        "witnesses": {key: _witness(mask, strides, radices) for key, mask in masks.items()},
        "essential": essential,
    }, (radices, strides, result, full.bit_length())
