"""A separate paper audit over integer cells. No example is parsed or run."""
from __future__ import annotations

from collections import Counter

from .local_predicate_cases import BANDS, DOMAINS, digest, freeze, require


def _runs(values):
    answer = []
    for x in sorted(set(values)):
        if not answer or x != answer[-1][1] + 1:
            answer.append([x,x])
        else:
            answer[-1][1] = x
    return answer


def _combine(intervals):
    # Sweep count differences at inclusive left and exclusive right events.
    deltas = Counter()
    for left, right in intervals:
        deltas[left] += 1
        deltas[right+1] -= 1
    total, result = 0, []
    for cut in sorted(deltas):
        change = deltas[cut]
        if total == 0 and change:
            start = cut
        total += change
        if total == 0 and change:
            result.append([start,cut-1])
    require(total == 0, "unclosed integer cells")
    return result


def _ordered(t, name):
    """Across each cell all comparisons are constant, and the output is
    the cell, a fixed point or an unconstrained independent input.
    """
    lower, upper = DOMAINS[t]
    a, b = BANDS[t]
    c, d = a-3, b+4
    cuts = sorted({lower,upper+1, a,a+1,b,b+1,c,c+1,d,d+1})
    cells = [(lo, e-1) for lo,e in zip(cuts,cuts[1:])]
    results = []
    for left, right in cells:
        same = [(left,right)]
        low, high = right < a, left > b
        between = not low and not high
        # Some tests limit the selected expression only up to the current
        # short-circuit operand. Later comparisons impose no predicate.
        allowed = {
            "below": low, "same-unit-0": low, "same-unit-1": high, "reversed": high,
            "same-unit-2": between, "equal": left == a, "early-equality": left == a,
            "early-range": between, "split-range": between, "negated-range": between,
            "two-guards": between, "strict-pair": left > a and right < b,
            "rhs-and": not low, "rhs-or": not high, "rhs-nested": between, "left-first": True,
            "two-points": left in (c,d), "disconnected": left == c or between, "gap": low or high,
            "sliced-gap": not low and left != b, "through-parameter": between, "forward-copy": between,
            "backward-copy": between, "copy-chain": not low, "retained-copy": left == a,
            "alias-rebind": True, "parameter-reset": True, "partial-join": True, "unrelated": True,
            "restored": True, "contradiction": low and not low, "flag-contradiction": False,
            "lost-path": d == c, "tautology": low or not low,
        }
        fixed = {
            "overwritten": [(d,d)] if left == a else [],
            "new-input": [(lower,upper)] if left == a else [],
            "prior-write": [(lower,upper)] if left == a else [],
            "clamp": [(a,a)] if low else [(b,b)] if high else same,
            "conditional-cap": [(c,c)] if high else same,
            "overwrite-join": [(c,c)] if right <= a else [(d,d)],
            "correlated-join": [(c,c)], "complementary": [(d,d),(c,c)],
            "early-join": same if left in (c,d) else [],
            "paired-names": [(c,c)], "chosen-view": [(lower,upper)] if left == a else [],
        }
        require((name in allowed) != (name in fixed), "missing or duplicate case class")
        results.extend((same if allowed[name] else []) if name in allowed else fixed[name])
    return _combine(results)


def _quot(x, y):
    # Java integer division rounds toward zero, even for negative values.
    return (abs(x) // abs(y)) * (-1 if (x < 0) != (y < 0) else 1)


def _small(t, key):
    values = []
    for x in (range(19) if t == "char" else range(-9, 10)):
        if key in {"normal-only", "zero-denominator-removed", "exception-dominates"} and x == 0:
            continue
        possibilities = {
            "scale": [x+x+x], "square": [abs(x)**2], "paired-difference": [x-x],
            "paired-sum": [x+x], "reverse": [7 + (-x)], "symmetric": [] if x < 0 else [-x],
            "division": [_quot(x,4)], "remainder": [x-5*_quot(x,5)],
            "zero-denominator-removed": [_quot(x,x)] if x else [],
            "normal-only": [_quot(12,x)] if x else [],
            "mask": [(x%2) + 4*((x//4)%2)], "flip": [-x-1],
            "narrow-storage": [int.from_bytes(bytes([(125+x)%256]), "big", signed=True)],
            "new-value": [x+4], "discrete-join": [k*5 for k in (1,3)],
            "guarded-transform": [x-2] if x+2 > 7 else [], "exception-dominates": [],
        }
        values.extend(possibilities[key])
    return _runs(values)


def _edge(t, key):
    bits = 32 if t == "int" else 64
    low, high = -(1 << (bits-1)), (1 << (bits-1))-1
    def signed(x):
        return int.from_bytes((x % (1 << bits)).to_bytes(bits//8, "big"), "big", signed=True)
    # Translation by one preserves order except at the unique modular seam.
    if key == "wrapped-compare":
        return [[low, high-1]]
    if key == "closed-limit":
        return [[low,high]]
    if key in {"wire-below","wire-above"}:
        edge = (1 << 53)-1
        origin = edge if key == "wire-above" else edge-2
        return _runs(range(origin,origin+3))
    points = []
    for x in (*range(low,low+3), *range(high-2,high+1)):
        mask, answer = {
            "top": (x==high, x), "bottom": (x==low, x),
            "edge-up": (x>=high-2, signed(x+1)), "edge-down": (x<=low+2, signed(x-1)),
            "negate": (x<=low+2, signed(-x)), "quotient": (x<=low+2,signed(_quot(x,-1))),
            "double": (x>=high-2, signed(x+x)), "increment-test": (signed(x+1)<x,x),
            "decrement-test": (signed(x-1)>x,x), "never-less": (x<low,x),
            "last-positive": (x>high-2,x), "first-negative": (x<low+2,x),
            "promoted-before": (x>=high-2,x+1), "promoted-after": (x>=high-2,signed(x+1)),
        }[key]
        if mask:
            points.append(answer)
    return _runs(points)


def audit():
    questions, labels = freeze()
    rows = []
    for q, y in zip(questions, labels, strict=True):
        require(q["id"] == y["id"], "unmatched question")
        text = q["source"].encode()
        offset = q["site"]["byteOffset"]
        start, end = offset["start"],offset["end"]
        require(0 < start < end < len(text) and q["site"]["line"] == 1+text[:start].count(b"\n"),
                "bad selected span")
        selected = text[start:end].decode()
        require(selected.strip() == selected and "@" not in q["source"] and
                not any(token in selected for token in ("=", ";", "++", "--", "?", "{", "}")),
                "unexpected side effect or target")
        answer = {"ordered":_ordered, "bounded":_small, "extrema":_edge}[y["track"]](y["inputType"],y["family"])
        require(answer == y["runs"], "independent mathematical mismatch: "+y["family"])
        rows.append([q["id"], answer])
    return dict(count=len(rows), projection=digest(rows))

