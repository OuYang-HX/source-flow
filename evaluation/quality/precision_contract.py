"""Does the selected format preserve the exact fractional part of a layout coordinate?

This *additional* contract is explicit. In ordinary code a rounding error
need not matter at all. Fractions in (0,1) isolate the fractional part.
The predictor never receives the numerator, denominator or expected result.
"""
from __future__ import annotations

import json
from hashlib import sha256
from math import gcd

# Eleven distinct format selections. SQL here means SQLite literals only.
_FORMATS = (
    ("java", 32, "class Tile {float gap = @F;}"),
    ("java", 64, "class Tile {double gap = @;}"),
    ("go", 32, "package tile\nvar gap float32 = @\n"),
    ("go", 64, "package tile\nvar gap float64 = @\n"),
    ("rs", 32, "fn tile() { let gap = @f32; }"),
    ("rs", 64, "fn tile() { let gap = @f64; }"),
    ("js", 64, "const gap = @;"),
    ("ts", 64, "const gap: number = @;"),
    ("tsx", 64, "const gap: number = @;"),
    ("ets", 64, "let gap: number = @;"),
    ("sql", 64, "SELECT @;"),
)


def _text(top, bottom):
    """Long division to terminating decimal, with no binary conversion."""
    digits = []
    while top:
        if len(digits) == 64:
            raise ArithmeticError("non-terminating input")
        digit, top = divmod(top * 10, bottom)
        digits.append(str(digit))
    return "0." + "".join(digits)


def cases():
    # Each n/16 and n/25 serves as a known exact or non-binary control.
    # The last two lie in the binade [0.5,1). One sits on the first point
    # after 0.5, the other is halfway between those adjacent grid points.
    for ext, bits, template in _FORMATS:
        left, right = template.split("@")
        suffix = ("f" + str(bits) if ext == "rs" else "F" if ext == "java" and bits == 32 else "")
        p = {32: 24, 64: 53}[bits]
        for n, d, exact in (
            *((k, 16, True) for k in range(1, 16, 2)),
            *((k, 25, False) for k in range(1, 25) if gcd(k, 25) == 1),
            ((1 << (p - 1)) + 1, 1 << p, True),
            ((1 << p) + 1, 1 << (p + 1), False),
        ):
            plain = _text(n, d)
            start, end = len(left.encode()), len((left + plain + suffix).encode())
            yield (["tile." + ext, left + plain + right, start, end],
                   dict(numerator=n, denominator=d, format=f"binary{bits}", exact=exact))


def lock():
    rows = list(cases())
    fingerprint = lambda value: sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    queries, labels = zip(*rows, strict=True)
    if len(rows) != 330 or len(set(map(tuple, queries))) != 330:
        raise ValueError("changed coordinate protocol")
    return dict(inputSha256=fingerprint(queries), labelSha256=fingerprint(labels), examples=len(rows))
