"""Compare two subsets of the same explicitly ordered, finite input product."""
from __future__ import annotations


def valid(bits, count):
    """No integer coercion. Even the all-zero policy must specify every point."""
    return type(bits) is str and 1 <= len(bits) == count <= 256 and not set(bits) - {"0", "1"}


def compare(points, yes, required):
    """Compute directional differences and one complete input per nonempty side.

    Entry i in the public truth string corresponds to bit i internally.
    For SQL this compares the TRUE set. UNKNOWN never passes a filter.
    """
    if not valid(required, len(points)):
        raise ValueError("expected one acceptance bit per input")
    allowed = int(required[::-1], 2)
    extra, missing = yes & ~allowed, allowed & ~yes

    def example(mask):
        return list(points[(mask & -mask).bit_length() - 1]) if mask else None

    return dict(matches=not (extra or missing), extraCount=extra.bit_count(),
                missingCount=missing.bit_count(), extraWitness=example(extra), missingWitness=example(missing))
