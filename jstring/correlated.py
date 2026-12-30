"""Pure integer overrides in the existing Boolean-partitioned Java flow.

JoinedFlow already partitions the caller before evaluating the receiver and
actuals. Extend only the dynamic dispatch path, where a callee must have no
observable writes: alternative implementations share the same caller frame.
"""
from __future__ import annotations

from .conversions import _JAVA
from .dataflow import _Analysis
from .direct_calls import Target
from .domain import Step
from .model import children
from .receiver_sets import JoinedCalls, JoinedFlow


class _Dispatch(Target):
    __slots__ = ()


class CorrelatedCalls(JoinedCalls):
    def targets(self, flow, node, value):
        choices, proof = super().targets(flow, node, value)
        return tuple(_Dispatch(t.file, t.unit, t.params, t.arguments) for t in choices), proof


_PURE = {
    "block", "if_statement", "return_statement", "parenthesized_expression",
    "ternary_expression", "binary_expression", "unary_expression", "cast_expression",
    "integral_type", "character_literal", "decimal_integer_literal", "hex_integer_literal",
    "binary_integer_literal", "octal_integer_literal", "true", "false",
}


def _returns(statement):
    """Reject any possible normal fall-through, including malformed methods."""
    if statement is None:
        return False
    if statement.type == "block":
        sequence = children(statement)
        return bool(sequence) and _returns(sequence[-1])
    if statement.type == "if_statement":
        return all(_returns(statement.child_by_field_name(side))
                   for side in ("consequence", "alternative"))
    return statement.type == "return_statement" and len(children(statement)) == 1


def _pure(body, params, bindings):
    pending = [body]
    while pending:
        expr = pending.pop()
        if expr.type == "identifier":
            if bindings.declaration(expr) not in params:
                return False
        elif expr.type not in _PURE:
            return False
        pending.extend(children(expr))
    return _returns(body)


class CorrelatedFlow(JoinedFlow):
    def immediate(self, caller, run, node, target, args):
        result = super().immediate(caller, run, node, target, args)
        if result is not None or not isinstance(target, _Dispatch):
            return result

        method = target.unit
        body = method.child_by_field_name("body")
        if (not body or method.has_error or method.descendant_count > 256
                or method.end_byte - method.start_byte > 16384
                or len(args) != len(target.params)):
            return None
        caller.budget.spend(method.descendant_count)
        if any(self.storage_type(p, "java") not in _JAVA for p in target.params):
            return None
        unit = self.unit_for(method, "java")
        if unit.bindings.issues or not _pure(body, target.params, unit.bindings):
            return None
        ir = self.instructions(unit)
        if ir.reasons or tuple(ir.params) != target.params:
            return None
        # Actuals (including updates) were evaluated once, in caller order.
        # No fields, calls, allocation or writes are admitted in this body.
        nested = _Analysis(self, target.file, unit, caller.budget,
                           args=dict(zip(target.params, args, strict=True)),
                           context=(*caller.context, node), stack=caller.stack,
                           repeated=run.repeated)
        value, reasons = nested.query(method)
        if reasons or nested.opaque or value.kind != "integer":
            return None
        return value.via({Step(caller.file, node, "call"), Step(target.file, method, "callee")})
