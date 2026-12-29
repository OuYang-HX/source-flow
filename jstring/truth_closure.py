"""Lexical environments at definition, default initialization and invocation.

The planner only asks for enclosing frames when a local query needs them. A
callable can be read after its defining frame finishes if it is the sole value
returned, never invoked early or copied elsewhere. Ordinary parameter values
are inputs even when a default is present. No function body is executed.
"""
from __future__ import annotations

from typing import NamedTuple

from . import py_bindings
from .guard_values import expect
from .structure import FUNCTIONS
from .truth_scope import _contains


def children(node):
    return [n for n in node.named_children if not n.is_extra] if node else []


def one(node):
    items = children(node)
    expect(len(items) == 1, "expected one child")
    return items[0]


class EnclosingPython(py_bindings._Scope):
    """The one lambda being analyzed is opaque to the defining scope."""
    def __init__(self, owner, child):
        self.child = child
        super().__init__(owner, 4096)

    def _scan(self, node, depth, nested):
        if node == self.child and node.type == "lambda":
            # Defaults are evaluated separately. Neither assignment
            # expressions nor arbitrary calls may change the parent scope.
            return
        super()._scan(node, depth, nested)


def parameters(fn):
    params = fn.child_by_field_name("parameters")
    single = fn.child_by_field_name("parameter")
    for item in children(params) if params else ([single] if single else []):
        if item.type in {"positional_separator", "keyword_separator"}:
            continue
        if item.type == "identifier":
            yield item, None
        elif item.type in {"required_parameter", "optional_parameter"}:
            yield item.child_by_field_name("pattern"), item.child_by_field_name("value")
        elif item.type == "assignment_pattern":
            yield item.child_by_field_name("left"), item.child_by_field_name("right")
        elif item.type in {"default_parameter", "typed_default_parameter"}:
            yield item.child_by_field_name("name"), item.child_by_field_name("value")
        elif item.type == "typed_parameter":
            yield item.named_child(0), None
        else:
            raise ValueError("unsupported parameter list")


def phase(fn, point, py):
    """An ECMAScript default runs in the parameter scope, before the body."""
    if point == fn and fn.type == "lambda":
        return "create"
    params = fn.child_by_field_name("parameters")
    if not params or not _contains(params, point):
        return "body"
    for _, default in parameters(fn):
        if default == point:
            return "create" if py else "initialize"
    raise ValueError("unsupported nested default observation")


class Capture(NamedTuple):
    owner: object
    steps: tuple
    binding: str | None
    private_read: bool
    overwrite: bool = False


def _bound(stmt, fn):
    if stmt == fn and fn.type in {"function_declaration", "function_definition"}:
        return fn.child_by_field_name("name")
    if stmt.type == "expression_statement" and (expr := one(stmt)).type in {"assignment", "assignment_expression"}:
        if expr.child_by_field_name("right") == fn:
            return expr.child_by_field_name("left")
    if stmt.type in {"lexical_declaration", "variable_declaration"}:
        decl = one(stmt)
        if decl.child_by_field_name("value") == fn:
            return decl.child_by_field_name("name")
    return None


def _private(fn, point, stage, params):
    # Do not let a caller observe the captured graph itself or modify it on
    # another invocation. A selected result is also checked for escape.
    if stage == "create":
        return True
    body = fn.child_by_field_name("body")
    if body.type in {"block", "statement_block"}:
        items = children(body)
        if len(items) != 1 or items[0].type != "return_statement":
            return False
        body = one(items[0])
    if stage == "initialize":
        return (len(params) == 1 and body.type == "identifier" and params[0][0].type == "identifier"
                and params[0][0].text == body.text and params[0][1] == point)
    return body == point and all(value is None for _, value in params)


def _overwrites(store, fn, point, params):
    """Can every prior invocation's stores be killed before a read?

    A straight prefix of direct record stores to fixed keys followed by one
    local observation, no arguments, no suffix. Runtime checks additionally
    establish fresh receiver identities and reject reading a captured record
    in a right hand side. Even a partially completed earlier prefix can only
    have written locations overwritten again by this prefix.
    """
    if params or not store.prefix or store.phase != "body":
        return False
    body = children(fn.child_by_field_name("body"))
    if len(body) != len(store.prefix)+1 or not _contains(body[-1], point):
        return False
    last = body[-1]
    if last.type == "expression_statement":
        expr = one(last)
        if expr.type == "assignment":
            target = expr.child_by_field_name("left")
            if target.type != "identifier" or store._key(target) not in store.initial:
                return False
        elif expr != point:
            return False
    elif last.type in {"lexical_declaration", "variable_declaration"}:
        if one(last).child_by_field_name("name").type != "identifier":
            return False
    elif last.type != "return_statement":
        return False
    for stmt in store.prefix:
        if stmt.type != "expression_statement":
            return False
        expr = one(stmt)
        if expr.type not in {"assignment", "assignment_expression"}:
            return False
        left = expr.child_by_field_name("left")
        if left.type not in {"member_expression", "subscript", "subscript_expression"}:
            return False
        base = left.child_by_field_name("value" if store.py else "object")
        if not base or base.type != "identifier" or store._key(base) in store.initial:
            return False
        if left.type != "member_expression":
            key = left.child_by_field_name("subscript" if store.py else "index")
            if not key or key.type not in {"string", "integer", "number"}:
                return False
    return True


def plan(store, limit):
    fn, point, stage = store.owner, store.point, store.phase
    stmt = fn
    for _ in range(16):
        if stmt.parent is None or stmt.parent.type in {"block", "statement_block"}:
            break
        stmt = stmt.parent
    else:
        raise ValueError("closure nesting limit exceeded")
    body = stmt.parent
    owner = body.parent if body else None
    expect(owner and owner.type in FUNCTIONS and body == store._body(owner),
           "unproven captured binding")
    expect(owner.descendant_count <= 4096 and body.named_child_count <= limit,
           "closure size limit exceeded")
    items = children(body)
    expect(stmt in items, "missing binding statement")
    before = items[:items.index(stmt)]
    params = list(parameters(fn))
    if stage == "create":
        # Python defaults are evaluated before the new function is assigned.
        # The callee's parameters and writes are invisible at this point.
        expect(stmt == fn or _bound(stmt, fn) is not None
               or stmt.type == "return_statement" and one(stmt) == fn, "unproven creation order")
        return Capture(owner, tuple(before), None, True)
    last = items[-1]
    expect(last.type == "return_statement", "uncertain closure escape")
    binding = None
    if stmt == last:
        expect(one(last) == fn, "unsupported returned expression")
    else:
        target = _bound(stmt, fn)
        expect(target and target.type == "identifier", "unproven closure binding")
        binding = store._key(target)
        expect(store._key(one(last)) == binding, "unsupported returned closure")
        pending = [body]
        while pending:
            node = pending.pop()
            if node == fn or node == target or node == last:
                continue
            if node.type in {"identifier", "shorthand_property_identifier"}:
                if node.type != "identifier":
                    raise ValueError("possible implicit capture")
                expect(store._key(node) != binding, "possible closure reuse")
            pending.extend(node.named_children)
    # Unobserved parameter initialization must not change the outer frame.
    for name, value in params:
        store._key(name)
        if value is not None and value != point:
            pending = [value]
            while pending:
                node = pending.pop()
                expect(node.type not in {"call", "call_expression", "new_expression", "update_expression",
                       "assignment_expression", "augmented_assignment_expression", "named_expression"}
                       and not (node.type == "unary_expression" and node.child_by_field_name("operator").type == "delete"),
                       "possible side effect in default")
                pending.extend(node.named_children)
    return Capture(owner, tuple(n for n in items[:-1] if n != stmt),
                   binding, _private(fn, point, stage, params), _overwrites(store, fn, point, params))
