"""Count the union and multiplicity of lexicographic index intervals, without reading a DB."""
from __future__ import annotations

from dataclasses import dataclass

from .sql_indexes import _need
from .sql_ordered_prefix import Access, _CAP, _prefix


@dataclass(frozen=True, slots=True)
class RangeWork(Access):
    low: int
    high: int
    weight: int
    maximum: int


def count(spec, columns, indexes, branches):
    _need(len(indexes) == 1, "expected exactly one ordered index")
    keys, name = indexes[0]
    _need(len(keys) == len(set(keys)) > 0 and set(keys) <= columns, "expected distinct index keys")
    _need(all(type(n) is int for n in (spec.low, spec.high, spec.weight, spec.maximum)) and
          -(2**31) <= spec.low <= spec.high < 2**31 and 0 < spec.weight < 2**53 and
          0 <= spec.maximum < 2**53, "invalid dense integer domain")
    width = spec.high - spec.low + 1
    total = spec.weight * width ** len(columns)
    _need(total < 2**53, _CAP)
    if any(t.type == "keyword_unique" for t in name.parent.children):
        _need(spec.weight == 1 and (len(keys) == len(columns) or width == 1),
              "dense data conflicts with unique index")
    intervals, prefixes = [], []
    for branch in branches:
        # A contradiction on any declared column rules out the whole branch.
        if any(b < spec.low or a > spec.high for a, b in branch.values()):
            continue
        size = _prefix(keys, branch)
        _need(size, "a feasible branch lacks a leading index constraint")
        lo = hi = 0
        for key in keys[:size]:
            lower, upper = branch[key]
            lo = lo * width + max(lower, spec.low) - spec.low
            hi = hi * width + min(upper, spec.high) - spec.low
        # The rest of the row is unconstrained during the range scan.
        scale = spec.weight * width ** (len(columns) - size)
        intervals.append((lo * scale, (hi + 1) * scale))
        prefixes.append(size)
    visits = sum(end - start for start, end in intervals)
    _need(visits < 2**53, _CAP)
    merged = []
    for start, end in sorted(intervals):
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    rows = sum(b - a for a, b in merged)
    return dict(rows=rows, visits=visits, tableRows=total, scanRanges=merged, prefixes=prefixes,
                minKey=spec.low, maxKey=spec.high, rowsPerTuple=spec.weight, maximumRows=spec.maximum,
                comparison="over-limit" if rows > spec.maximum else "within-limit")
