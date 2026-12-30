"""Partition a bounded Java flow by Boolean input values.

The partition is on entry values. The ordinary interpreter still updates
parameters, executes arguments in order and computes loop fixed points.
Only observed values at the requested point are merged. A query is never
answered from an unfinished subset of the partitions.
"""
from __future__ import annotations

from collections import OrderedDict
from functools import partial
from itertools import product

from .dataflow import _Analysis, _Budget, _render
from .domain import Limit, Step, UNKNOWN, join, literal
from .integer_calls import IntegerCalls
from .integer_storage import IntegerFlow
from .integer_writes import _embedded, instructions
from .ir import Instructions
from .predicates import declared


class PartitionCalls(IntegerCalls):
    updates = True


def _instructions(unit):
    base = instructions(unit)
    if (not base.reasons or base.lang != "java" or base.graph is not unit.cfg or
            any(e["kind"] == "exception" for e in base.edges)):
        return base
    if "_argument_ir" not in unit.__dict__:
        unit._argument_ir = Instructions(unit, embedded=partial(_embedded, calls=True))
    return unit._argument_ir


def _parameters(ir):
    # Prefer a reused input over one read only once. A single read can
    # still correlate the values of several downstream definitions.
    if ir.reasons or ir.node.descendant_count > 4096 or not ir.params:
        return ()
    candidates = [(len(uses), decl) for decl, kind, uses, _ in ir.bindings.references()
                  if kind == "parameter" and uses and declared(decl, "java") == "boolean"]
    candidates.sort(key=lambda item: (-item[0], item[1].start_byte))
    limit = min(4, (32768 // ir.node.descendant_count).bit_length()-1)
    return tuple(decl for _, decl in candidates[:limit])


class _Family:
    def __init__(self, owner, file, unit, ir, params):
        self.weight = unit.node.descendant_count * (1 << len(params))
        self.frames = []
        self.ir = ir
        self.last = None
        for values in product((False, True), repeat=len(params)):
            args = {p: literal(b).via({Step(file, p, "input")}) for p, b in zip(params, values, strict=True)}
            self.frames.append(_Analysis(owner, file, unit, _Budget(), args=args))

    def project(self, owner, node):
        # State and constraints ask two questions about the same value.
        # Retain only the latest immutable projection, never a partial one.
        if self.last is not None and self.last[0] == node:
            return self.last[1], []
        budget = _Budget()
        value = None
        selected = self.ir.selected(node) if node != self.ir.node else []
        for frame in self.frames:
            frame.request(owner, node, budget=budget)
            answer, reasons = frame.query(node)
            if reasons:
                if frame.reasons:
                    return UNKNOWN, reasons
                # No execution of a selected block in this partition. Do
                # not confuse an unmodelled operand of a visited statement
                # with a path that never arrived at the statement.
                if node == self.ir.node and frame.exit is None:
                    continue
                if selected and not any(i in frame.observed for i in selected):
                    continue
                return UNKNOWN, reasons
            value = answer if value is None else join(value, answer)
        if value is None:
            return UNKNOWN, ["no partition provided an observation"]
        self.last = node, value
        return value, []


class PartitionFlow(IntegerFlow):
    instructions = staticmethod(_instructions)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._families = OrderedDict()
        self._weight = 0

    def _evaluate(self, key, file, node, unit):
        report, count, fallback = self._projection(key, file, node, unit)
        # An interval can remain true by type alone across a call whose
        # body was not resolved. Do not conflate it with a closed derivation.
        unresolved = {"unresolved-call", "call-index-limit", "recursive-or-deep-call", "unsupported-callee",
                      "unsupported-parameter", "unresolved-exit"}
        report.update(partitionCount=count, partitionFallback=fallback,
                      unresolvedCall=any(step["role"] in unresolved for step in report["evidence"]))
        return report

    def _projection(self, key, file, node, unit):
        ir = self.instructions(unit)
        cache_key = (file, unit.node)
        family = self._families.get(cache_key)
        try:
            if family is None:
                params = _parameters(ir)
                if not params:
                    return super()._evaluate(key, file, node, unit), 1, False
                family = _Family(self, file, unit, ir, params)
                while self._families and (self._weight + family.weight > 32768 or len(self._families) >= 32):
                    self._weight -= self._families.popitem(last=False)[1].weight
                self._families[cache_key] = family
                self._weight += family.weight
            else:
                self._families.move_to_end(cache_key)
            value, reasons = family.project(self, node)
        except Limit:
            if cache_key in self._families:
                self._weight -= self._families.pop(cache_key).weight
            # A budget stop discards the worklist, including any completed
            # members. Preserve the unpartitioned conservative answer.
            return super()._evaluate(key, file, node, unit), 1, True
        return self._transport(key, _render(key, value, reasons)), len(family.frames), False
