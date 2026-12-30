"""Total visits to a set of statement calls during one function entry."""
from __future__ import annotations

from itertools import product

from tree_sitter import Node

from . import loops
from .decision_errors import Exhausted, Unsupported, is_strict
from .invocations import _MAX_COUNT, _Plan, _Summary, _budget, _original_lines, _require
from .structure import enclosing, position


def _base(file, node):
    result = dict(kind="call-totals", scope="per-function-entry", file=file)
    if isinstance(node, Node):
        result.update(position(node))
    return result


def unknown(file, node, reason):
    return dict(_base(file, node), complete=False, status="unknown", comparison="unknown",
                reasons=[reason], assumptions=[], evidence=[])


def report(file, node, maximum, lo, hi, evidence, assumptions):
    comparison = ("within-limit" if hi <= maximum else
                  "over-limit" if lo > maximum else "crosses-limit")
    return dict(_base(file, node), complete=True, status="exact" if lo == hi else "range",
                minCount=str(lo), maxCount=str(hi), comparison=comparison,
                reasons=[], assumptions=assumptions,
                evidence=[dict(item, file=file) for item in evidence])


class _TotalsPlan(_Plan):
    """Reuse single-call validation and emit a count stage for every selected site."""

    def __init__(self, root, unit, sites):
        self.pending = set(sites)
        self.first = sites[0]
        # The parent records evidence for the first selected site at construction.
        super().__init__(root, unit, self.first)
        _require(not self.pending, "expected all selected calls as direct statements")

    def call(self, node):
        self.selected = node if node in self.pending else None
        stage = super().call(node)
        if stage == "count":
            self.pending.remove(node)
            if node != self.first:
                self.note("call", node)
        return stage


def _analyze(root, unit, sites):
    python = unit.lang == "python"
    fn = unit.node
    _require(fn.type == ("function_definition" if python else "method_declaration")
             and fn.child_by_field_name("body") and fn.child_by_field_name("parameters"),
             "expected an ordinary function with a body")
    _require(all(s.type == ("call" if python else "method_invocation")
                 and s.parent and s.parent.type == "expression_statement"
                 and enclosing(s) == fn for s in sites), "expected direct calls in this function")
    plan = _TotalsPlan(root, unit, sites)
    flags = sorted(plan.flags)
    if flags:
        plan.note("parameters", fn.child_by_field_name("parameters"))
    summary = _Summary()
    # Each assignment is fixed throughout the entry, including all loop iterations.
    counts = [summary.block(plan.body, dict(zip(flags, values)))[0]
              for values in product((False, True), repeat=len(flags))]
    assumptions = ["valid program and ordinary execution",
                   "direct callbacks resolve, return normally and have no side effects"]
    if plan.uses_range:
        assumptions.append("standard Python builtins")
    if plan.annotation_assumption:
        assumptions.append(plan.annotation_assumption)
    if python and flags:
        assumptions.append("branch parameters are plain booleans")
    return min(counts), max(counts), plan.evidence, assumptions


def describe(flow, file: str, node: Node, unit, *, contract=None) -> dict:
    """Require a whole function and an explicit tuple of distinct source call sites."""
    try:
        _require(isinstance(contract, tuple) and len(contract) == 2,
                 "expected call selections and a maximum")
        sites, maximum = contract
        _require(type(maximum) is int and 0 <= maximum < _MAX_COUNT, "invalid maximum")
        _require(isinstance(sites, tuple) and 1 <= len(sites) <= 16
                 and all(isinstance(s, Node) for s in sites)
                 and len({s.byte_range for s in sites}) == len(sites),
                 "expected one to sixteen distinct calls")
        root = flow.ev.root_of(file)
        _require(root and not root.has_error and isinstance(node, Node) and unit
                 and unit.lang == flow.ev.language_of(file) and unit.lang != "sql"
                 and unit.node == node and flow.ev.exact_node(file, *node.byte_range) == node,
                 "unsupported function selection or snapshot")
        _budget(node.descendant_count <= 2048 and node.end_byte - node.start_byte <= 65536,
                 "call totals syntax limit exceeded")
        _require(all(node.start_byte <= s.start_byte < s.end_byte <= node.end_byte
                     and flow.ev.exact_node(file, *s.byte_range) == s for s in sites),
                 "expected calls in the selected snapshot and function")
        if unit.lang in {"python", "java"}:
            if unit.lang == "python":
                _original_lines(flow.ev, file)
            result = _analyze(root, unit, sites)
        else:
            from .portable_totals import Unsupported as Outside, analyze
            try:
                result = analyze(flow, file, node, unit, sites)
            except Outside as exc:
                if is_strict():
                    raise Unsupported(str(exc)) from exc
                return unknown(file, node, str(exc))
        return report(file, node, maximum, *result)
    except loops._Unknown as exc:
        if is_strict():
            raise Unsupported(str(exc)) from exc
        return unknown(file, node, str(exc))
    except RecursionError as exc:
        if is_strict():
            raise Exhausted("call totals nesting limit exceeded") from exc
        return unknown(file, node, "call totals nesting limit exceeded")
