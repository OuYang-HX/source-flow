"""Project a difference through short Java copy chains with one common input.

Each piece (lo, hi, delta) denotes z + delta over ORIGINAL input z in
[lo, hi]. Signed promotion, arithmetic wrap and explicit cast are separate
steps. Never combine endpoints from different input pieces. An abandoned
proof leaves the ordinary interval or relational answer in place.
"""
from __future__ import annotations

from .conversions import _JAVA, java_offset
from .domain import MAX_ALTERNATIVES, MAX_EVIDENCE, Step
from .predicates import parts
from .stable_constraints import _ComposedFlow, _ComposedObserver, _intersect
from .stable_copies import _type, _unwrap

_DEPTH = 8
_PIECES = 8


def _wrap(pieces, change, target):
    """Split at every wrap boundary, checking the count before iterating."""
    period = 1 << target.bits
    result = []
    for lo, hi, old in pieces:
        delta = old + change
        first = (lo + delta - target.lower) // period
        last = (hi + delta - target.lower) // period
        if last - first + 1 > _PIECES - len(result):
            return None
        for turn in range(first, last + 1):
            shift = delta - turn * period
            start, end = max(lo, target.lower - shift), min(hi, target.upper - shift)
            if result and result[-1][1] + 1 == start and result[-1][2] == shift:
                result[-1] = (result[-1][0], end, shift)
            else:
                result.append((start, end, shift))
    return result


def _step(init):
    expr = _unwrap(init)
    cast = None
    if expr.type == "cast_expression":
        target = expr.child_by_field_name("type")
        operand = expr.child_by_field_name("value")
        if (not target or target.type != "integral_type" or target.end_byte - target.start_byte > 5 or
                not operand or not (cast := _JAVA.get(target.text.decode()))):
            return None
        expr = _unwrap(operand)
    delta = bits = 0
    if expr.type == "binary_expression":
        items = parts(expr)
        if len(items) != 3 or items[1].type not in {"+", "-"}:
            return None
        expr, other = _unwrap(items[0]), _unwrap(items[2])
        if items[1].type == "+" and other.type == "identifier":
            expr, other = other, expr
        literal = java_offset(other)
        if not literal:
            return None
        delta, bits = literal
        if items[1].type == "-":
            delta = -delta
    if expr.type == "identifier":
        return expr, delta, bits, cast
    return None


def _project(flow, frame, node):
    names = flow.ir.bindings
    steps = []
    for depth in range(_DEPTH + 1):
        flow.budget.spend()
        slot = names.declaration(node)
        target = _type(flow, slot)
        if not target or slot == node:
            return None
        value = frame.env.get(slot)
        if (not value or value.kind != "integer" or None in (value.lower, value.upper)
                or not target.lower <= value.lower <= value.upper <= target.upper):
            return None
        if names.unchanged_parameter(node):
            break
        init = names.initializer(node)
        if (depth == _DEPTH or not init or init.end_byte > node.start_byte or init.descendant_count > 32
                or init.end_byte - init.start_byte > 512
                or slot.parent.parent.type != "local_variable_declaration"):
            return None
        operation = _step(init)
        if not operation:
            return None
        node, delta, bits, cast = operation
        steps.append((init, delta, bits, cast, target, value.lower, value.upper))

    pieces = [(value.lower, value.upper, 0)]
    kind = target
    for _, delta, bits, cast, dest, lower, upper in reversed(steps):
        if bits:
            kind = _JAVA["long" if max(bits, kind.bits) == 64 else "int"]
            pieces = _wrap(pieces, delta, kind)
        if cast and pieces:
            kind = cast
            pieces = _wrap(pieces, 0, kind)
        if not pieces or kind.lower < dest.lower or kind.upper > dest.upper:
            return None
        # Restrict the original input by the reachable range of this
        # particular local. Gaps never change the slope of a piece.
        pieces = [(max(a, lower-k), min(b, upper-k), k) for a, b, k in pieces
                  if a+k <= upper and b+k >= lower]
        if not pieces:
            return None
        flow.budget.spend(len(pieces))
        kind = dest
    return slot, pieces, [step[0] for step in steps]


def _differences(xs, ys):
    # Each partition is sorted and disjoint. Sweep only overlapping pairs.
    values = set()
    i = j = 0
    while i < len(xs) and j < len(ys):
        a, b, dx = xs[i]
        c, d, dy = ys[j]
        if a <= d and c <= b:
            values.add(dx - dy)
        i += b <= d
        j += d <= b
    return [(v, v) for v in sorted(values)]


class _PiecewiseObserver(_ComposedObserver):
    def _binary_result(self, left, op, right, a, b, width):
        base = super()._binary_result(left, op, right, a, b, width)
        if (op != "-" or width not in (32, 64) or self.flow.cycles or base.kind != "integer"
                or base.exact or self.flow.budget.remaining < 512):
            return base
        x, y = _unwrap(left), _unwrap(right)
        if x.type != "identifier" or y.type != "identifier":
            return base
        lhs = _project(self.flow, self.frame, x)
        rhs = _project(self.flow, self.frame, y) if lhs else None
        if not rhs or lhs[0] != rhs[0]:
            return base
        intervals = _differences(lhs[1], rhs[1])
        if not intervals:
            return base
        self.flow.budget.spend(len(intervals) * (2 + MAX_ALTERNATIVES))
        result = _intersect(base, intervals, width)
        if result != base:
            origin = {Step(self.file, n, "stable copy") for n in lhs[2] + rhs[2]}
            path = result.steps.union(a.steps, b.steps, origin)
            if len(path) > MAX_EVIDENCE:
                return base
            return result.via(path)
        return base


class _PiecewiseFlow(_ComposedFlow):
    interpreter = _PiecewiseObserver


def describe(view, file, node, unit):
    if unit.lang != "java":
        return dict(complete=False, status="unsupported", reasons=["requires Java integral storage"])
    if view._piecewise_flow is None:
        from .receiver_calls import ReceiverCalls
        resolver = ReceiverCalls(view.evaluator, unit_for=view._unit)
        view._piecewise_flow = _PiecewiseFlow(view.evaluator, resolver, view._unit)
    return view._piecewise_flow.describe("inferred", file, node, unit)
