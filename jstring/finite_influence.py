"""Coordinate influence on exact Java int returns over a closed input box."""
from __future__ import annotations

from itertools import product

from tree_sitter import Node

from . import int_summaries as base
from .int_summaries import IntSummaryContract
from .model import children
from .structure import position


class _Rows(base._Query):
    """Keep only entry results in addition to the summary's usual evidence."""

    def summarize(self, plan, dimensions):
        self.entry = plan
        self.table = {}
        return super().summarize(plan, dimensions)

    def invoke(self, plan, args):
        value, trace = super().invoke(plan, args)
        if plan is self.entry:
            self.table[args] = value
        return value, trace


def _trend(up, down, equal):
    if up and down:
        return "nonmonotone"
    if up:
        return "nondecreasing" if equal else "strictly-increasing"
    if down:
        return "nonincreasing" if equal else "strictly-decreasing"
    return "constant" if equal else "fixed"


def _axis(table, dimensions, index, declaration):
    """Every slice is contiguous. Each strict change has a unit-step witness."""
    axis = dimensions[index]
    up = down = equal = 0
    increase = decrease = None
    # Lexicographic product order breaks ties between minimal witnesses.
    for args in product(*dimensions):
        if args[index] == axis[-1]:
            continue
        other = args[:index] + (args[index] + 1,) + args[index + 1:]
        before, after = table[args], table[other]
        if after > before:
            up += 1
            if increase is None:
                increase = dict(fromInputs=list(args), toInputs=list(other), fromValue=before, toValue=after)
        elif after < before:
            down += 1
            if decrease is None:
                decrease = dict(fromInputs=list(args), toInputs=list(other), fromValue=before, toValue=after)
        else:
            equal += 1
    status = "changes" if up or down else "invariant" if equal else "fixed"
    return dict(index=index, declaration=declaration, interval=[axis[0], axis[-1]], status=status,
                monotonicity=_trend(up, down, equal), comparisons=up + down + equal,
                increasing=up, decreasing=down, equal=equal, increaseWitness=increase, decreaseWitness=decrease)


def describe(flow, file: str, node: Node, unit, *, contract: IntSummaryContract | None = None) -> dict:
    """Compare one argument at a time, conditional on the entire supplied domain."""
    location = position(node) if isinstance(node, Node) else {}
    try:
        methods = base._bind(flow, file, node, unit, contract)
        dimensions, size = base._ranges(contract, children(node.child_by_field_name("parameters")))
        query = _Rows(flow, file, methods)
        root = query.plan(unit)
        base._require(len(root.params) == len(dimensions), base._DOMAIN)
        # Run the original summary through its final work and observation checks.
        # Never combine partial answers from separately budgeted singleton calls.
        values, _ = query.summarize(root, dimensions)
        base._require(len(query.table) == size and all(k in query.table for k in product(*dimensions))
                      and sorted(set(query.table.values())) == values, "incomplete integer return table")
        rows = [_axis(query.table, dimensions, i, base._at(file, slot))
                for i, slot in enumerate(root.params)]
    except (ValueError, RecursionError, OverflowError) as exc:
        reason = str(exc) if isinstance(exc, base._Unknown) else "unconfirmed Java integer influence"
        return dict(kind="finite-influence", **location, complete=False, status="unknown", reasons=[reason],
                    assumptions=[], inputs=None, parameters=[])
    return dict(kind="finite-influence", **location, complete=True, status="exact", reasons=[],
                inputs=size, parameters=rows,
                assumptions=["Java SE 21 primitive integer semantics", "ordinary calls to isolated static methods",
                             "full Cartesian product of the supplied closed intervals",
                             "one argument varies with all other arguments held fixed"])
