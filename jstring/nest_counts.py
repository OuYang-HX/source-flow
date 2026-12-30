"""Exact counts for one to six nested loops.

A loop depends on at most one earlier index, so independent subtrees
multiply for each fixed parent value. Summing a subtree over its own
index raises the degree by at most one. Consequently the final polynomial
has degree at most six. With n and constants in 0..1_000_000 every loop
has at most 1_000_001 choices, even along inclusive chains, so the count
is at most 1_000_001**6. Python integers keep all intermediates exact.
"""

from math import comb

_LIMIT = 1_000_000
_DEPTH = 6


def _value(poly, n):
    return sum(a * comb(n, d) for d, a in enumerate(poly))


def evaluate(coefficients, n):
    """Evaluate a tuple of one to seven ordinary integer coefficients."""
    if (type(coefficients) is not tuple or not 1 <= len(coefficients) <= _DEPTH + 1
            or any(type(a) is not int for a in coefficients)
            or type(n) is not int or not 0 <= n <= _LIMIT):
        raise ValueError("expected an integer coefficient tuple and n in 0..1000000")
    return _value(coefficients, n)


def _trim(values):
    while len(values) > 1 and not values[-1]:
        values.pop()
    return tuple(values)


def _multiply(left, right):
    # For degree <= D the Newton coefficients are successive forward
    # differences at zero. Only D+1 samples are needed, independent of n.
    row = [_value(left, k) * _value(right, k)
           for k in range(len(left) + len(right) - 1)]
    result = []
    while row:
        result.append(row[0])
        row = [b - a for a, b in zip(row, row[1:])]
    return _trim(result)


def coefficients(bounds):
    """Return a[d] for sum(a[d] * comb(n, d)) counting innermost visits.

    bounds is an outer-to-inner tuple of (kind, x, inclusive) triples.
    Use ('input', 0, ...), ('constant', value, ...) or ('index', i, ...)
    for the zero-based index of an earlier loop. All ranges start at zero.
    """
    if type(bounds) is not tuple or not 1 <= len(bounds) <= _DEPTH:
        raise ValueError("expected a tuple of one to six bounds")
    for i, item in enumerate(bounds):
        if type(item) is not tuple or len(item) != 3:
            raise ValueError("expected a bound triple")
        kind, x, inclusive = item
        if (type(kind) is not str or type(x) is not int or type(inclusive) is not bool
                or not ((kind == "input" and x == 0)
                        or (kind == "constant" and 0 <= x <= _LIMIT)
                        or (kind == "index" and 0 <= x < i))):
            raise ValueError(f"invalid bound at depth {i}")

    products = [(1,)] * len(bounds)
    total = (1,)
    for i in reversed(range(len(bounds))):
        kind, x, inclusive = bounds[i]
        # sum_{k < b} C(k,d) = C(b,d+1). Include k=b by adding
        # the original product polynomial once.
        prefix = [0, *products[i]]
        if inclusive:
            for d, a in enumerate(products[i]):
                prefix[d] += a
        poly = _trim(prefix)
        if kind == "index":
            products[x] = _multiply(products[x], poly)
        else:
            if kind == "constant":
                poly = (_value(poly, x),)
            total = _multiply(total, poly)
    return total

def entry_polynomials(bounds):
    """Count entries to the last body, and to every body in the chain.

    A prefix of length k describes every visit to body k. Summing the
    prefix polynomials includes work at levels with no children at a
    particular size. Six prefixes cost at most six bounded solves.
    """
    last = coefficients(bounds)
    total = list(last) + [0] * (len(bounds) + 1 - len(last))
    for end in range(1, len(bounds)):
        for degree, value in enumerate(coefficients(bounds[:end])):
            total[degree] += value
    return last, _trim(total)
