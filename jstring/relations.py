"""Bounded integer order proofs on acyclic Java statement graphs.

Each path carries a closed difference-bound matrix. Index zero denotes the
constant zero. A comparison is definite only if its opposite has no model in
any incoming matrix. No machine-integer arithmetic is rewritten as a
mathematical difference.
"""
from __future__ import annotations

from collections import deque

from .predicates import parts
from .structure import position

_BITS = {b"byte": 8, b"short": 16, b"int": 32, b"long": 64}
_ORDER = {"<", "<=", ">", ">=", "==", "!="}
_BLOCKS = {"entry", "exit", "branch", "statement", "return", "throw"}
_MAX_SLOTS = 16
_MAX_PATHS = 8
_MAX_CELLS = 262_144
_MAX_DEPTH = 32
_MAX_EVIDENCE = 64


class _Stop(Exception):
    """Discard all partial proofs if the graph or search exceeds its bounds."""


def _limits(slot):
    decl = slot.parent
    if decl.child_by_field_name("dimensions"):
        return None
    if decl.type == "variable_declarator":
        decl = decl.parent
        if decl.type != "local_variable_declaration":
            return None
    elif decl.type != "formal_parameter":
        return None
    hint = decl.child_by_field_name("type")
    if not hint or hint.type != "integral_type" or hint.end_byte - hint.start_byte > 5:
        return None
    bits = _BITS.get(hint.text)
    if bits:
        sign = 1 << (bits - 1)
        return -sign, sign - 1
    return None


def _grouped(node):
    # IR's general unwrap also strips some reference casts.
    while node.type == "parenthesized_expression":
        items = [c for c in node.named_children if not c.is_extra]
        if len(items) != 1:
            break
        node = items[0]
    return node


def _literal(node):
    negative = False
    if node.type == "unary_expression":
        items = parts(node)
        if len(items) != 2 or items[0].type not in {"-", "+"}:
            return None
        negative = items[0].type == "-"
        node = items[1]
    if node.type != "decimal_integer_literal" or node.end_byte - node.start_byte > 80:
        return None
    digits = node.text.replace(b"_", b"")
    wide = digits.endswith((b"L", b"l"))
    if wide:
        digits = digits[:-1]
    if not digits.isdigit() or len(digits) > 1 and digits.startswith(b"0"):
        return None
    sign = 1 << (63 if wide else 31)
    value = -int(digits) if negative else int(digits)
    return value if -sign <= value < sign else None


def _union(a, b):
    if not a or not b or a == b:
        return a or b
    matrices = tuple(dict.fromkeys(a + b))
    if len(matrices) > _MAX_PATHS:
        raise _Stop("integer relation path limit exceeded")
    return matrices


def _write(matrix, target, source, low, high):
    """Replace one variable with source + [low, high], forgetting its old value.

    Source zero and the full storage range implement a kill. The submatrix
    projects out the previous variable because all paths are already closed.
    """
    result = []
    for i, row in enumerate(matrix):
        if i == target:
            values = [value + high for value in matrix[source]]
            values[target] = 0
            result.append(tuple(values))
        else:
            result.append((*row[:target], row[source] - low, *row[target + 1:]))
    return tuple(result)


class Relations:
    """Compute once per unit, retaining observations, not live path matrices."""

    def __init__(self, unit):
        self.reasons = []
        self.values = {}
        self.excluded = set()
        if unit.lang != "java" or unit.node.type not in {"method_declaration", "constructor_declaration"}:
            self.reasons = ["integer relations require a Java method or constructor"]
            return
        self.ir = unit.ir
        if self.ir.reasons:
            self.reasons = list(self.ir.reasons)
            return
        try:
            self._solve(unit)
        except _Stop as exc:
            self.reasons = [str(exc)]
            self.values.clear()
            self.excluded.clear()

    def _term(self, node):
        """Return (slot, offset). Only constants have a nonzero offset."""
        node = _grouped(node)
        if node.type == "identifier":
            index = self.slots.get(self.ir.bindings.declaration(node))
            return (index, 0) if index else None
        constant = _literal(node)
        return (0, constant) if constant is not None else None

    def _spend(self):
        self.remaining -= len(self.ranges) ** 2
        if self.remaining < 0:
            raise _Stop("integer relation matrix limit exceeded")

    def _bound(self, paths, left, right, strict=False):
        """Intersect with left <= right (or <). A new shortest path uses
        the inserted edge at most once unless it creates a negative cycle.
        """
        x, a = left
        y, b = right
        bound = b - a - int(strict)
        result = []
        for matrix in paths:
            if matrix[x][y] <= bound:
                result.append(matrix)
            elif matrix[y][x] + bound >= 0:
                self._spend()
                rows = []
                for row in matrix:
                    via = row[x] + bound
                    rows.append(tuple(min(old, via + tail)
                                      for old, tail in zip(row, matrix[y], strict=True)))
                result.append(tuple(rows))
        return tuple(result)

    def _compare(self, paths, left, op, right):
        if op in {"==", "!="}:
            equal = self._bound(self._bound(paths, left, right), right, left)
            different = _union(self._bound(paths, left, right, True),
                               self._bound(paths, right, left, True))
            return (equal, different) if op == "==" else (different, equal)
        if op in {">", ">="}:
            left, right = right, left
        strict = op in {"<", ">"}
        return self._bound(paths, left, right, strict), self._bound(paths, right, left, not strict)

    def _split(self, paths, node, depth=0):
        """Evaluate both outcomes, entering a short-circuit RHS only when needed."""
        if not paths:
            return (), ()
        if depth > _MAX_DEPTH:
            raise _Stop("integer relation expression limit exceeded")
        node = _grouped(node)
        if node.type not in {"unary_expression", "binary_expression"}:
            return paths, paths
        items = parts(node)
        if len(items) == 2 and items[0].type == "!":
            no, yes = self._split(paths, items[1], depth + 1)
        elif len(items) == 3 and items[1].type in {"&&", "||"}:
            yes, no = self._split(paths, items[0], depth + 1)
            if items[1].type == "&&":
                yes, other = self._split(yes, items[2], depth + 1)
                no = _union(no, other)
            else:
                other, no = self._split(no, items[2], depth + 1)
                yes = _union(yes, other)
        elif len(items) == 3 and items[1].type in _ORDER:
            left, right = self._term(items[0]), self._term(items[2])
            if left is None or right is None:
                return paths, paths
            yes, no = self._compare(paths, left, items[1].type, right)
        else:
            return paths, paths
        self.values[node] = bool(yes) if bool(yes) != bool(no) else None
        return yes, no

    def _assign(self, paths, ins):
        target = self.slots[ins.slot]
        low, high = self.ranges[target]
        source = 0
        action = ins.action
        if action.kind == "bind" and action.value is not None:
            # Inspect the original RHS before any cast removal in lowering.
            parent = action.target.parent
            rhs = parent.child_by_field_name("value" if parent.type == "variable_declarator" else "right")
            term = self._term(rhs) if rhs else None
            if term:
                slot, offset = term
                lo, hi = self.ranges[slot]
                if low <= lo + offset and hi + offset <= high:
                    source, low, high = slot, offset, offset
        result = []
        for matrix in paths:
            self._spend()
            result.append(_write(matrix, target, source, low, high))
        return tuple(dict.fromkeys(result))

    def _solve(self, unit):
        ir = self.ir
        for block in ir.blocks:
            if block["kind"] not in _BLOCKS:
                raise _Stop("unsupported integer relation control: " + block["kind"])
        self.slots, self.ranges = {}, [(0, 0)]
        for slot in ir.slots:
            if limits := _limits(slot):
                self.slots[slot] = len(self.ranges)
                self.ranges.append(limits)
        if len(self.slots) > _MAX_SLOTS:
            raise _Stop("integer relation slot limit exceeded")
        # Even a self-comparison would be a spurious proof on an unfinished
        # local declaration. Parameters alone need no definition analysis.
        if len(ir.slots) != len(ir.params):
            if unit.reaching.reasons:
                raise _Stop(unit.reaching.reasons[0])
            if any(use["mayBeUnassigned"] for use in unit.reaching.uses):
                raise _Stop("possibly uninitialized local in integer relation unit")
        self.remaining = _MAX_CELLS
        top = tuple(tuple(hi - lo if i != j else 0 for j, (lo, _) in enumerate(self.ranges))
                    for i, (_, hi) in enumerate(self.ranges))
        # Include disconnected predecessors in the topological order. Missing
        # states are bottom only after *all* incoming transfers are complete.
        degree = [0] * len(ir.code)
        self.ancestors = [0] * len(ir.code)
        for edge in ir.edges:
            degree[edge["to"]] += 1
        pending = deque(i for i, count in enumerate(degree) if not count)
        incoming = {0: (top,)}
        while pending:
            src = pending.popleft()
            paths = incoming.pop(src, ())
            if not paths and self.ancestors[src] & 1:
                # Reject disconnected source after a terminator. Only exclude a
                # block that had a graph path from entry before refinement.
                self.excluded.add(src)
            yes = no = paths
            for ins in ir.code[src]:
                if not paths:
                    break
                if ins.action.value is not None:
                    outcomes = self._split(paths, ins.action.value)
                    if ins.action.kind == "test":
                        yes, no = outcomes
                if ins.slot in self.slots:
                    paths = self._assign(paths, ins)
            for dst, arm in ir.succ[src]:
                if dst != 1:  # No query needs a union of the method's exits.
                    flow = yes if arm == "true" else no if arm == "false" else paths
                    incoming[dst] = _union(incoming.get(dst, ()), flow)
                    self.ancestors[dst] |= self.ancestors[src] | (1 << src)
                degree[dst] -= 1
                if not degree[dst]:
                    pending.append(dst)
        if any(degree):
            raise _Stop("cyclic integer relation control")

    def _evidence(self, block, node):
        # Source positions in the predecessor cone, not a minimal proof core.
        evidence = [dict(role="declaration", **position(slot)) for slot in self.slots
                    if slot.start_byte <= node.end_byte]
        for i, code in enumerate(self.ir.code):
            if not self.ancestors[block] & (1 << i):
                continue
            for ins in code:
                if ins.action.kind == "test" or ins.slot in self.slots:
                    role = "guard" if ins.action.kind == "test" else "write"
                    evidence.append(dict(role=role, block=i, **position(ins.region)))
        if block not in self.excluded and node != self.ir.nodes[block]:
            evidence.append(dict(role="expression", block=block, **position(self.ir.nodes[block])))
        evidence.append(dict(role="query", block=block, **position(node)))
        return sorted(evidence, key=lambda p: p["byteOffset"]["start"])

    def describe(self, node):
        selected = [] if self.reasons else self.ir.selected(node)
        result = dict(kind="integer-relations", complete=False, selectedBlocks=selected,
                      reasons=self.reasons, mayReach=None, value=None, evidence=[])
        if self.reasons:
            return result
        if len(selected) != 1 or selected[0] < 2:
            return dict(result, reasons=["no single executable relation block"])
        block = selected[0]
        expr = _grouped(node)
        value = self.values.get(expr)
        if block not in self.excluded and value is None:
            reason = ("both integer relation outcomes remain possible" if expr in self.values
                      else "no evaluated signed integer comparison")
            return dict(result, reasons=[reason])
        evidence = self._evidence(block, node)
        if len(evidence) > _MAX_EVIDENCE:
            return dict(result, reasons=["integer relation evidence limit exceeded"])
        return dict(result, complete=True, mayReach=block not in self.excluded,
                    value=value, evidence=evidence)
