"""Bounded Java copy proofs for identifier reads in a single method.

Bindings supplies lexical identity, dominating initializers and whole-method
write checks. JLS 5.1.2, 5.6 and 15.18.2 require promotion and signed wrap
*before* widening on assignment. A second operation needs another wrap.
"""
from __future__ import annotations

from dataclasses import dataclass

from tree_sitter import Node

from .conversions import _JAVA, java_offset
from .predicates import declared, parts


@dataclass(frozen=True, slots=True)
class CopyStep:
    declaration: Node
    initializer: Node
    delta: int
    bits: int
    storage_bits: int


@dataclass(frozen=True, slots=True)
class StableCopy:
    """Value = signed_wrap(root + delta, bits), with 0 meaning identity.

    Steps in evaluation order retain source locations. Only substitute where
    root is live. Do not combine a second arithmetic offset with this wrap.
    """
    root: Node
    delta: int
    bits: int
    storage_bits: int
    steps: tuple[CopyStep, ...]


def _unwrap(node):
    while node.type == "parenthesized_expression":
        items = parts(node)
        if len(items) != 3:
            return node  # Unsupported shape cannot match an atom.
        node = items[1]
    return node


def _type(flow, slot):
    if slot is None or slot.parent.type not in {"formal_parameter", "variable_declarator"}:
        return None
    token = declared(slot, "java", storage=True)
    return _JAVA.get(token) if flow.storage.get(slot) == token else None


@dataclass(frozen=True, slots=True)
class ComposedCopy:
    """Multiple arithmetic steps have no single delta or wrap width."""
    root: Node
    steps: tuple[CopyStep, ...]


def stable_copy(flow, node: Node, *, composed=False) -> StableCopy | ComposedCopy | None:
    """Follow at most four copies to an unchanged parameter or literal local."""
    names = flow.ir.bindings
    if names.lang != "java" or names.issues or node.type != "identifier":
        return None
    slot = names.declaration(node)
    target = _type(flow, slot)
    if not target or slot == node:
        return None
    storage_bits = target.bits
    steps = []
    delta = bits = 0
    for depth in range(5):
        flow.budget.spend()
        if names.unchanged_parameter(node):
            break
        init = names.initializer(node)
        if (init is None or init.end_byte > node.start_byte or init.descendant_count > 32
                or init.end_byte - init.start_byte > 512
                or slot.parent.parent.type != "local_variable_declaration"):
            return None
        expr = _unwrap(init)
        if number := java_offset(expr):
            # A literal local has the same value even on loop re-entry.
            if not target.lower <= number[0] <= target.upper or number[1] > max(32, target.bits):
                return None
            break
        if depth == 4:
            return None
        offset = width = 0
        if expr.type == "binary_expression":
            items = parts(expr)
            if (bits and not composed) or len(items) != 3 or items[1].type not in {"+", "-"}:
                return None
            expr, rhs = _unwrap(items[0]), _unwrap(items[2])
            if items[1].type == "+" and rhs.type == "identifier":
                expr, rhs = rhs, expr
            if not (number := java_offset(rhs)):
                return None
            offset, width = number
            if items[1].type == "-":
                offset = -offset
        if expr.type != "identifier":
            return None
        source = names.declaration(expr)
        typ = _type(flow, source)
        if not typ:
            return None
        result = typ
        if width:
            delta, bits = offset, max(typ.bits, width)
            width = bits
            result = _JAVA["long" if bits == 64 else "int"]
        if result.lower < target.lower or result.upper > target.upper:
            return None
        steps.append(CopyStep(slot, init, offset, width, target.bits))
        node, slot, target = expr, source, typ
    if composed and sum(bool(step.bits) for step in steps) > 1:
        return ComposedCopy(slot, tuple(reversed(steps)))
    return StableCopy(slot, delta, bits, storage_bits, tuple(reversed(steps)))
