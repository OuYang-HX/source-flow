"""A small independent proof that a statement cannot receive normal control.

Only statement lists with single entry are considered. An abrupt predecessor
cuts its suffix even when unrelated expressions cannot be lowered to the IR.
A failed proof never supplies evidence that execution *can* reach a point.
"""
from __future__ import annotations

from .control import _NESTED, _TRANSFERS
from .direct_calls import Unresolved
from .domain import MAX_EVIDENCE
from .structure import FUNCTIONS, position

_LANGS = {"java", "python", "javascript", "typescript", "tsx", "arkts"}
_BLOCKS = {"block", "statement_block", "constructor_body"}
_BOUNDARIES = _NESTED | {"generator_function", "generator_function_declaration",
                         "class_static_block", "switch_body", "switch_block",
                         "decorated_definition", "type_annotation"}
_OTHER_ENTRY = {"labeled_statement", "switch_case", "switch_default", "switch_label"}


class _Stop(Exception):
    """No conclusion after budget exhaustion or uncertain scope."""


class _Proof:
    def __init__(self, resolver):
        self.remaining = 256
        self.resolver = resolver
        self.calls = 8
        self.stack = set()

    def spend(self, n=1):
        self.remaining -= n
        if self.remaining < 0:
            raise _Stop()

    def parts(self, node):
        self.spend(node.child_count)
        return [n for n in node.named_children if not n.is_extra]

    def abrupt_call(self, file, call, level):
        # Resolve an eager standalone call. A return leaves its own function
        # normally, so reject even a possible early return inside the callee.
        if (self.resolver is None or call.type not in {"call", "call_expression", "method_invocation"}
                or self.calls <= 0 or len(self.stack) >= 4):
            return None
        self.calls -= 1
        try:
            target = self.resolver.resolve(file, call)
        except Unresolved:
            return None
        method = target.unit
        body = method.child_by_field_name("body")
        if (method in self.stack or method.has_error or body is None or body.type not in _BLOCKS
                or method.descendant_count > 1024 or method.parent is None
                or method.parent.type == "decorated_definition"):
            return None
        todo = [body]
        while todo:
            item = todo.pop()
            if item.type in _BOUNDARIES | {"return_statement", "yield", "yield_expression", "await",
                                            "await_expression", "decorator"}:
                return None
            todo.extend(self.parts(item))
        self.stack.add(method)
        try:
            result = self.cuts(target.file, body, level + 1)
        finally:
            self.stack.remove(method)
        if result and all(role in {"throw", "call", "callee"} for _, _, role in result):
            return [(file, call, "call"), (target.file, method, "callee"), *result]
        return None

    def cuts(self, file, node, level=0):
        """Prove absence of normal completion, recording each branch's witness."""
        if node is None or node.is_extra:
            return None
        if level >= 24:
            raise _Stop()
        self.spend()
        kind = node.type
        if kind in _TRANSFERS:
            return [(file, node, _TRANSFERS[kind])]
        if kind == "expression_statement":
            parts = self.parts(node)
            if len(parts) == 1:
                return self.abrupt_call(file, parts[0], level)
        if kind in _BLOCKS:
            for stmt in self.parts(node):
                if proof := self.cuts(file, stmt, level + 1):
                    return proof
        if kind in {"else_clause", "finally_clause"}:
            parts = self.parts(node)
            if len(parts) == 1:
                return self.cuts(file, parts[0], level + 1)
        if kind == "if_statement":
            self.spend(node.child_count)
            alts = node.children_by_field_name("alternative")
            # Multiple elif clauses are separate alternatives in Python.
            if len(alts) != 1 or alts[0].type == "elif_clause":
                return None
            a = self.cuts(file, node.child_by_field_name("consequence"), level + 1)
            if a and (b := self.cuts(file, alts[0], level + 1)):
                return a + b
        if kind == "try_statement":
            for child in self.parts(node):
                if child.type == "finally_clause":
                    return self.cuts(file, child, level + 1)
        return None

    def before(self, unit, file, selected):
        body = unit.child_by_field_name("body")
        if body is None or body.type not in _BLOCKS:
            return None
        stmt, proof = selected, None
        while stmt != body:
            self.spend()
            if stmt.type in _BOUNDARIES or stmt.type in _OTHER_ENTRY:
                return None
            parent = stmt.parent
            if parent is None or parent == unit:
                return None
            if proof is None and parent.type in _BLOCKS:
                prev = stmt.prev_named_sibling
                while prev is not None:
                    self.spend()
                    if prev.type in _OTHER_ENTRY:
                        break
                    if proof := self.cuts(file, prev):
                        break
                    prev = prev.prev_named_sibling
            stmt = parent
        return proof


def exclude(analysis, node, resolver=None):
    ir = analysis.ir
    if (ir.lang not in _LANGS or ir.node.type not in FUNCTIONS or ir.node == node
            or ir.node.has_error or ir.node.descendant_count > 8192
            or any("limit" in issue or "exceeded" in issue for issue in analysis.reasons)):
        return None
    try:
        proof = _Proof(resolver).before(ir.node, analysis.file, node)
    except _Stop:
        return None
    if not proof or len(proof) > MAX_EVIDENCE:
        return None
    return dict(complete=True, reasons=[], kind="block-reachability", scope="statement",
                basis="normal-completion", mayReach=False, expressionObserved=False,
                selectedBlocks=[], reachedBlocks=[], excludedBlocks=[],
                graphReasons=list(analysis.reasons),
                evidence=[dict(file=f, role=r, **position(n)) for f, n, r in proof])
