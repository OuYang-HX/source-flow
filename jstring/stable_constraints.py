"""Opt-in relations between stable local copies and their integral origins."""
from __future__ import annotations

from dataclasses import replace

from .conversions import _Input, _JAVA
from .difference_bounds import difference_segments
from .domain import MAX_ALTERNATIVES, Step, evidence
from .inferred_constraints import _unwrap
from .receiver_calls import ReceiverFlow, _Observer


def _intersect(value, spans, width):
    """Wrap each branch separately, then intersect with the ordinary result."""
    if value.kind != "integer" or value.lower is None or value.upper is None:
        return value
    target = _JAVA["long" if width == 64 else "int"]
    intervals = []
    for span in spans:
        for start, end in _Input(None, (span,), False).cast(target).spans:
            lo, hi = max(start, value.lower), min(end, value.upper)
            if lo <= hi:
                intervals.append((lo, hi))
    if not intervals:
        # No common result means we cannot justify any further restriction.
        return value
    if value.values:
        possible = tuple(n for n in value.values if any(l <= n <= r for l, r in intervals))
        if not possible:
            return value
    elif all(r-l < MAX_ALTERNATIVES for l, r in intervals):
        possible = tuple(sorted({n for l, r in intervals for n in range(l, r+1)}))
    else:
        possible = ()
    if possible and len(possible) <= MAX_ALTERNATIVES:
        return replace(value, values=possible, lower=min(possible), upper=max(possible))
    return replace(value, lower=min(l for l, _ in intervals), upper=max(r for _, r in intervals))


class _StableObserver(_Observer):
    def __init__(self, flow, block, frame):
        flow.stable_copies = True
        super().__init__(flow, block, frame)

    def _binary_result(self, left, op, right, a, b, width):
        if (op == "-" and width in {32, 64} and not self.flow.cycles
                and a.kind == b.kind == "integer"):
            x, y = _unwrap(left), _unwrap(right)
            if x.type == y.type == "identifier":
                names = self.flow.ir.bindings
                if names.declaration(x) != names.declaration(y):
                    sources = []
                    parts = difference_segments(self.flow, self.frame, x, y, sources)
                    value = self.apply(op, a, b, width)
                    if parts and not value.exact:
                        charge = len(parts) * (2 + MAX_ALTERNATIVES)
                        if charge > self.flow.budget.remaining // 2:
                            return value
                        self.flow.budget.spend(charge)
                        result = _intersect(value, parts, width)
                        if result != value:
                            steps = {Step(self.file, node, "stable copy") for node in sources}
                            return result.via(evidence(a.steps, b.steps, steps))
                    return value
        return super()._binary_result(left, op, right, a, b, width)


class StableFlow(ReceiverFlow):
    interpreter = _StableObserver
    typed_stops = True


class _ComposedObserver(_StableObserver):
    def __init__(self, flow, block, frame):
        flow.composed_copies = True
        super().__init__(flow, block, frame)


class _ComposedFlow(StableFlow):
    interpreter = _ComposedObserver


def describe_composed(view, file, node, unit):
    """Isolate reports, failed analyses and receiver resolution by mode."""
    if unit.lang != "java":
        return dict(complete=False, status="unsupported", reasons=["requires Java integral storage"])
    if view._composed_flow is None:
        from .receiver_calls import ReceiverCalls
        resolver = ReceiverCalls(view.evaluator, unit_for=view._unit)
        view._composed_flow = _ComposedFlow(view.evaluator, resolver, view._unit)
    return view._composed_flow.describe("inferred", file, node, unit)
