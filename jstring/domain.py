"""Small immutable abstract values for one source snapshot.

Different scalar kinds never compare equal through Python's bool/int equality.
The empty alternatives tuple denotes an unknown value, never the empty set.
An unreachable control-flow edge is represented by a missing frame.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import NamedTuple

from tree_sitter import Node

from .scalar import _KINDS, _Unknown, _arithmetic, _compare, _integer

MAX_ALTERNATIVES = 8
MAX_EVIDENCE = 64


class Limit(ValueError):
    """A stable, source-free reason to return an incomplete fact."""


class WorkLimit(Limit):
    """An actual resource stop, distinct from an unsupported operation."""


class Step(NamedTuple):
    file: str
    node: Node
    role: str


class Address(NamedTuple):
    file: str
    site: Node
    context: tuple[Node, ...]


def evidence(*paths):
    path = frozenset().union(*paths)
    if len(path) > MAX_EVIDENCE:
        raise WorkLimit("data-flow evidence limit exceeded")
    return path


@dataclass(frozen=True, slots=True)
class Datum:
    kind: str = "unknown"
    values: tuple = ()
    lower: int | None = None
    upper: int | None = None
    nullness: str = "maybe"
    ref: Address | None = None
    steps: frozenset[Step] = frozenset()

    @property
    def exact(self):
        return len(self.values) == 1

    def via(self, *paths):
        steps = evidence(self.steps, *paths)
        if steps == self.steps:
            return self
        if type(self) is not Datum:
            return replace(self, steps=steps)
        # This hot path changes only provenance. Reuse the immutable payload.
        return Datum(self.kind, self.values, self.lower, self.upper, self.nullness, self.ref, steps)


@dataclass(frozen=True, slots=True)
class AllocationSet(Datum):
    """Optional may-alias set. A strong heap update still needs the unique ref."""
    sites: frozenset[Address] = frozenset()


MAX_RECEIVERS = 4
UNKNOWN = Datum()
NOT_NULL = Datum(nullness="non-null")
INT = Datum("integer", nullness="non-null")
BOOL = Datum("boolean", nullness="non-null")


def literal(value):
    kind = _KINDS[type(value)]
    bound = value if kind == "integer" else None
    return Datum(kind, (value,), bound, bound, "null" if value is None else "non-null")


def reference(address, steps):
    return Datum("reference", nullness="non-null", ref=address, steps=steps)


def interval(lo, hi, steps):
    if lo is not None and lo == hi:
        return literal(lo).via(steps)
    return Datum("integer", lower=lo, upper=hi, nullness="non-null", steps=steps)


def alternatives(kind, values, steps):
    ordered = tuple(sorted(set(values)))
    if kind == "integer":
        lo, hi = ordered[0], ordered[-1]
        if len(ordered) > MAX_ALTERNATIVES:
            return interval(lo, hi, steps)
    else:
        lo = hi = None
    if len(ordered) > MAX_ALTERNATIVES:
        return NOT_NULL.via(steps)
    return Datum(kind, ordered, lo, hi, "null" if kind == "null" else "non-null", steps=steps)


def join(a, b, widen=False):
    if a == b:
        return a
    steps = evidence(a.steps, b.steps)
    if a.kind == "reference" and isinstance(a, AllocationSet) and isinstance(b, AllocationSet):
        if a.nullness != "non-null" or b.nullness != "non-null":
            return UNKNOWN.via(steps)
        sites = a.sites | b.sites
        if len(sites) > MAX_RECEIVERS:
            # Never keep only an arbitrary prefix of the possible allocations.
            return NOT_NULL.via(steps)
        single = next(iter(sites)) if len(sites) == 1 else None
        return AllocationSet("reference", nullness="non-null", ref=single, steps=steps, sites=sites)
    if a.kind != b.kind or a.ref != b.ref:
        return (NOT_NULL if a.nullness == b.nullness == "non-null" else UNKNOWN).via(steps)
    if a.kind == "unknown":
        return (NOT_NULL if a.nullness == b.nullness == "non-null" else UNKNOWN).via(steps)
    if a.ref is not None:
        return replace(a, steps=steps, nullness=a.nullness if a.nullness == b.nullness else "maybe")
    if a.values and b.values and (not widen or set(b.values) <= set(a.values)):
        return alternatives(a.kind, a.values + b.values, steps)
    if a.kind == "integer":
        lo = None if a.lower is None or b.lower is None else min(a.lower, b.lower)
        hi = None if a.upper is None or b.upper is None else max(a.upper, b.upper)
        return interval(None if widen and lo != a.lower else lo, None if widen and hi != a.upper else hi, steps)
    return Datum(a.kind, nullness="non-null", steps=steps)


def _ordered(op, a, b):
    # A bound is useful for comparisons even when only one end is known.
    if op in {">", ">="}:
        return _ordered("<" if op == ">" else "<=", b, a)
    if op in {"<", "<="}:
        if a.upper is not None and b.lower is not None and _compare(op, a.upper, b.lower, "python"):
            return True
        if a.lower is not None and b.upper is not None and not _compare(op, a.lower, b.upper, "python"):
            return False
    if op in {"==", "===", "!=", "!=="}:
        if ((a.lower is not None and b.upper is not None and a.lower > b.upper)
                or (a.upper is not None and b.lower is not None and a.upper < b.lower)):
            return op in {"!=", "!=="}
    return None


_COMPARE = {"==", "!=", "===", "!==", "<", "<=", ">", ">=", "is", "is not"}
_JS = {"javascript", "typescript", "tsx", "arkts"}


def binary(op, a, b, lang):
    """Lift checked scalar operations; never take a partial Cartesian product."""
    steps = evidence(a.steps, b.steps)
    if op in {"is", "is not", "==", "!=", "===", "!=="} and (a.kind == "null" or b.kind == "null"):
        other = a if b.kind == "null" else b
        # Python equality can invoke user code. JS loose equality also matches undefined.
        if ((lang == "python" and op in {"is", "is not"}) or lang in {"java", "go"}
                or (lang in _JS and op in {"===", "!=="})):
            if other.nullness != "maybe":
                return literal((other.nullness == "null") == (op in {"is", "==", "==="})).via(steps)
    if a.values and b.values and len(a.values) * len(b.values) <= 32:
        results = []
        try:
            for x in a.values:
                for y in b.values:
                    if op in _COMPARE:
                        val = _compare(op, x, y, lang)
                        val = int(val) if lang == "c" else val
                    elif op == "+" and a.kind == b.kind == "string" and lang in _JS | {"java", "python", "go"}:
                        if len(x) + len(y) > 1024:
                            raise _Unknown("string length limit exceeded")
                        val = x + y
                    else:
                        val = _arithmetic(op, x, y, lang)
                    results.append(val)
        except (_Unknown, ValueError, ArithmeticError):
            return UNKNOWN.via(steps)
        if all(type(v) is type(results[0]) for v in results):
            return alternatives(_KINDS[type(results[0])], results, steps)
    if a.kind == b.kind == "integer":
        if op in _COMPARE and (known := _ordered(op, a, b)) is not None:
            return literal(int(known) if lang == "c" else known).via(steps)
        if op in {"+", "-", "*"} and None not in (a.lower, a.upper, b.lower, b.upper):
            try:
                ends = [_arithmetic(op, x, y, lang) for x in (a.lower, a.upper) for y in (b.lower, b.upper)]
            except _Unknown:
                return UNKNOWN.via(steps)
            return interval(min(ends), max(ends), steps)
    return UNKNOWN.via(steps)


def narrow(value, op, test, lang, *, bound=_integer):
    """Meet a typed value with one simple predicate. None means contradiction."""
    if test is None:
        if not ((lang == "python" and op in {"is", "is not"})
                or (lang in {"java", "go"} and op in {"==", "!="})
                or (lang in _JS and op in {"===", "!==", "!="})):
            return value
        if op in {"is", "==", "==="}:
            return None if value.nullness == "non-null" else literal(None).via(value.steps)
        return None if value.nullness == "null" else replace(value, nullness="non-null")
    if value.kind == "boolean" and type(test) is bool and op in {"==", "!=", "===", "!=="}:
        wanted = test == (op in {"==", "==="})
        if value.values and wanted not in value.values:
            return None
        return literal(wanted).via(value.steps)
    if value.kind != "integer" or type(test) is not int or op not in _COMPARE - {"is", "is not"}:
        return value
    if value.values:
        kept = tuple(v for v in value.values if _compare(op, v, test, lang))
        return alternatives("integer", kept, value.steps) if kept else None
    lo, hi = value.lower, value.upper
    try:
        if op in {"==", "===", ">", ">="}:
            floor = bound(test + int(op == ">"), lang)
            lo = max(lo, floor) if lo is not None else floor
        if op in {"==", "===", "<", "<="}:
            ceiling = bound(test - int(op == "<"), lang)
            hi = min(hi, ceiling) if hi is not None else ceiling
        if op in {"!=", "!=="}:
            if lo == test:
                lo = bound(lo + 1, lang)
            if hi == test:
                hi = bound(hi - 1, lang)
    except _Unknown:
        return value
    if lo is not None and hi is not None and lo > hi:
        return None
    return interval(lo, hi, value.steps)
