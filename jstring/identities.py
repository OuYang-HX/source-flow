"""Bounded disjunctive projection of local references at one program point.

A freshly allocated object has a unique identity on an acyclic path. Its
fields can escape or be replaced without rebinding local variables. Preserve
correlation across branch assignments instead of intersecting two points-to
sets at a join. An untracked reference is a distinct lattice value, *never*
a fresh object. No conclusions about heap effects or callee return values.
"""
from __future__ import annotations

from collections import OrderedDict
from itertools import combinations

from .object_syntax import fresh, unwrap
from .structure import FUNCTIONS, position

_LANGS = {"java", "javascript", "typescript", "tsx", "arkts", "python"}
_MAX_FRAMES = 32
_MAX_STEPS = 16384
_MAX_PAIRS = 256
_EXCEPTIONS = {"exception", "throw", "uncaught", "resume", "finally"}


class _Stop(Exception):
    """Discard partial evidence on exhaustion."""


def _unknown(reasons):
    return dict(complete=False, kind="local-identities", reasons=list(reasons), variables=[],
                pairs=[], allocations=[], frames=None)


def _primitive(decl):
    owner = decl.parent
    if owner and owner.child_by_field_name("dimensions"):
        return False
    if owner and owner.type == "variable_declarator":
        owner = owner.parent
    hint = owner and owner.child_by_field_name("type")
    return bool(hint and hint.type in {"integral_type", "floating_point_type", "boolean_type"})


def _alternatives(node):
    if node.type == "conditional_expression":
        parts = [c for c in node.named_children if not c.is_extra]
        if len(parts) == 3:
            return parts[1], parts[0], parts[2]
    if node.type == "ternary_expression":
        return tuple(node.child_by_field_name(key) for key in ("condition", "consequence", "alternative"))
    return None


def _flag(node):
    return {"true": True, "false": False}.get(unwrap(node).type)


class Identities:
    """Only frames along selected predecessors, cached within one syntax unit."""

    def __init__(self, unit):
        self.reports = OrderedDict()
        self.reasons = []
        if unit.lang not in _LANGS or unit.node.type not in FUNCTIONS:
            self.reasons = ["requires a supported function-local reference model"]
            return
        ir = self.ir = unit.ir
        if ir.reasons:
            self.reasons = list(ir.reasons)
            return
        if ir.node.has_error or ir.node.descendant_count > 8192 or len(ir.slots) > 64:
            self.reasons = ["incomplete or excessive local identity scope"]
            return
        # Nested closures and escaping write identities already fail lexical
        # binding checks. Dynamic scope operations need a separate barrier.
        if unit.lang != "java":
            stack = [ir.node]
            while stack:
                n = stack.pop()
                if (n.type in {"with_statement", "nonlocal_statement", "global_statement"}
                        or n.type == "identifier" and (n.end_byte - n.start_byte > 256
                        or n.text in {b"eval", b"exec", b"locals", b"vars"} or b"\\" in n.text)):
                    self.reasons = ["dynamic or uncertain local binding"]
                    return
                stack.extend(n.named_children)
        self.locals = ir.bindings.locals_in_order()
        self.primitive = {n for n in ir.slots if unit.lang == "java" and _primitive(n)}
        self.preds = [[] for _ in ir.code]
        for edge in ir.edges:
            source, label = edge["from"], edge["kind"]
            if label in {"true", "false"}:
                flag = _flag(ir.nodes[source])
                if flag is not None and flag != (label == "true"):
                    continue
            self.preds[edge["to"]].append((source, label))

    def _order(self, block):
        stack = [(block, False)]
        pending, done, order = set(), set(), []
        while stack:
            b, leaving = stack.pop()
            if b in done:
                continue
            if leaving:
                done.add(b)
                pending.remove(b)
                order.append(b)
            else:
                if b in pending:
                    raise _Stop("repeated allocation or cyclic predecessor")
                pending.add(b)
                stack.append((b, True))
                for src, label in self.preds[b]:
                    if label in _EXCEPTIONS:
                        raise _Stop("exceptional local identity transfer")
                    stack.append((src, False))
        return order

    def _assign(self, expr, frame, allocations, depth=0):
        if expr is None:
            return (None,)
        if depth >= 8 or expr.child_count > 64:
            raise _Stop("identity expression limit exceeded")
        expr = unwrap(expr)
        if fresh(expr, self.ir.lang):
            allocations[expr.start_byte] = expr
            return (expr.start_byte,)
        if expr.type == "identifier":
            decl = self.ir.bindings.declaration(expr)
            return (frame[self.ir.slots[decl]],) if decl in self.ir.slots else (None,)
        choice = _alternatives(expr)
        if choice and all(choice):
            condition, yes, no = choice
            flag = _flag(condition)
            arms = (yes, no) if flag is None else (yes if flag else no,)
            return tuple(v for arm in arms for v in self._assign(arm, frame, allocations, depth + 1))
        # Parameters, fields, boxing, callee results, and dynamic operations.
        return (None,)

    def _project(self, block):
        ir = self.ir
        after, allocations, remaining = {}, {}, _MAX_STEPS
        for b in self._order(block):
            states = {(None,) * len(ir.slots)} if b == 0 else set()
            for parent, _ in self.preds[b]:
                states.update(after[parent])
                if len(states) > _MAX_FRAMES:
                    raise _Stop("identity path limit exceeded")
            remaining -= len(states) * (1 + len(ir.slots) // 8)
            for ins in ir.code[b]:
                if ins.slot is None:
                    continue
                slot = ir.slots[ins.slot]
                expr = (ins.action.value if ins.action.kind == "bind" and ins.slot not in self.primitive
                        and not ins.conditional else None)
                changed = set()
                for state in states:
                    remaining -= (expr.descendant_count if expr is not None else 1) + len(state) // 8
                    if remaining < 0:
                        raise _Stop("identity work limit exceeded")
                    for token in self._assign(expr, state, allocations):
                        changed.add((*state[:slot], token, *state[slot + 1:]))
                        if len(changed) > _MAX_FRAMES:
                            raise _Stop("identity path limit exceeded")
                states = changed
            if remaining < 0:
                raise _Stop("identity work limit exceeded")
            after[b] = states
        if not after[block]:
            raise _Stop("no reachable identity point")
        return after[block], allocations

    def _result(self, node, block):
        states, allocations = self._project(block)
        ir = self.ir
        at_exit = block == 1
        variables, pairs, relevant = [], [], set()
        # Position belongs in the evidence. IDs must survive a whitespace
        # shift before a declaration for before/after comparison.
        order = {offset: i for i, offset in enumerate(sorted(allocations))}
        for decl, name, scope, start in self.locals:
            visible = (scope == ir.bindings.body if at_exit else
                       scope.start_byte <= node.start_byte and node.end_byte <= scope.end_byte
                       and start <= ir.nodes[block].end_byte)
            if not visible or decl in self.primitive:
                continue
            slot = ir.slots[decl]
            ids = {s[slot] for s in states}
            known = sorted(i for i in ids if i is not None)
            relevant.update(known)
            variables.append(dict(id=slot, name=name, declaration=position(decl), visible=True,
                                  objects=[order[i] for i in known], unknown=None in ids))
        if len(variables) * (len(variables) - 1) // 2 > _MAX_PAIRS:
            raise _Stop("identity pair limit exceeded")
        for a, b in combinations(variables, 2):
            i, j = a["id"], b["id"]
            if a["unknown"] or b["unknown"]:
                relation = "unknown"
            else:
                flags = {s[i] == s[j] for s in states}
                relation = "may" if len(flags) > 1 else "must" if True in flags else "distinct"
            pairs.append(dict(left=i, right=j, relation=relation))
        return dict(complete=True, reasons=[], kind="local-identities", selectedBlock=block,
                    point="exit" if at_exit else "after-statement", variables=variables, pairs=pairs,
                    frames=len(states),
                    allocations=[dict(id=order[k], **position(allocations[k])) for k in sorted(relevant)])

    def describe(self, node):
        if self.reasons:
            return _unknown(self.reasons)
        blocks = [1] if node == self.ir.node else list(self.ir.selected(node))
        if len(blocks) != 1 or blocks[0] == 0:
            return _unknown(["expected a single executable identity point"])
        block = blocks[0]
        # A different selected expression in the same block can have different
        # lexical visibility. Cache by exact node, never just by line.
        if node not in self.reports:
            try:
                result = self._result(node, block)
            except _Stop as exc:
                result = _unknown([str(exc)])
            self.reports[node] = result
            if len(self.reports) > 16:
                self.reports.popitem(last=False)
        self.reports.move_to_end(node)
        return self.reports[node]
