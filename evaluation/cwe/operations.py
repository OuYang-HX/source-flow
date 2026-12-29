"""Operand decisions for signed arithmetic exercises in Juliet Java 1.3.

The caller supplies a single syntax capture and its state and constraints.
These checks address only the mathematical operation at that capture.
"""
from __future__ import annotations

from tree_sitter import Node

from jstring.bindings import Bindings
from jstring.structure import enclosing


RULE_IDS: dict[str, int] = {
    "op-add": 190, "op-multiply": 190, "op-square": 190, "op-increment": 190,
    "op-subtract": 191, "op-multiply-low": 191, "op-decrement": 191,
    "op-narrow": 197, "op-index": 129, "op-size": 129, "op-floating": 369,
}
_WIDTH = {b"byte": 8, b"short": 16, b"int": 32, b"long": 64}
_BINARY = {"op-add": ("+", b"1"), "op-subtract": ("-", b"1"),
           "op-multiply": ("*", b"2"), "op-multiply-low": ("*", b"2")}


def _width(context: Node) -> int | None:
    typ = context.child_by_field_name("type")
    if typ and typ.type == "integral_type":
        return _WIDTH.get(typ.text)
    return None


def _declared(bindings: Bindings, node: Node) -> int | None:
    decl = bindings.declaration(node)
    if decl is None or decl.parent.child_by_field_name("dimensions"):
        return None
    parent = decl.parent
    if parent.type == "variable_declarator":
        parent = parent.parent
    if parent.type in {"formal_parameter", "local_variable_declaration"}:
        return _width(parent)
    return None


def _fits(lo: int, hi: int, bits: int) -> bool:
    limit = 1 << (bits - 1)
    return -limit <= lo <= hi < limit


def _bounds(facts: dict, bits: int) -> tuple[int, int, dict] | None:
    """An enclosing interval suffices for every operation in these exercises."""
    state = facts.get("state", {})
    if state.get("complete") is True:
        values = state.get("value")
        if state.get("kind") == "integer":
            values = [values]
        elif state.get("kind") != "finite" or state.get("elementKind") != "integer":
            return None
        if not isinstance(values, list) or not values or any(type(v) is not int for v in values):
            return None
        lo, hi = min(values), max(values)
        return (lo, hi, state) if _fits(lo, hi, bits) else None

    limits = facts.get("constraints", {})
    interval = limits.get("interval")
    if (limits.get("complete") is not True or limits.get("kind") != "integer"
            or not isinstance(interval, dict)):
        return None
    lo, hi = interval.get("lower"), interval.get("upper")
    if lo is None and hi is None:
        return None
    # Only a verified primitive declaration can close a one-sided interval.
    limit = 1 << (bits - 1)
    lo, hi = -limit if lo is None else lo, limit - 1 if hi is None else hi
    if type(lo) is int and type(hi) is int and _fits(lo, hi, bits):
        return lo, hi, limits
    return None


def _cast(value: Node) -> Node | None:
    while value.parent and value.parent.type == "parenthesized_expression":
        value = value.parent
    parent = value.parent
    if parent and parent.type == "cast_expression" and parent.child_by_field_name("value") == value:
        return parent
    return None


def _binary(rule: str, node: Node, bindings: Bindings, bits: int, lo: int, hi: int) -> str:
    expr = node.parent
    left, op, right = (expr.child_by_field_name(k) for k in ("left", "operator", "right"))
    if expr.type != "binary_expression" or not left or not op or not right:
        return "keep:shape"
    promoted = max(32, bits)
    if rule == "op-square":
        if (op.type != "*" or node not in (left, right) or left.type != "identifier"
                or right.type != "identifier" or bindings.declaration(left) != bindings.declaration(right)):
            return "keep:shape"
        # A negative endpoint can have the larger magnitude.
        lo, hi = 0, max(lo * lo, hi * hi)
    else:
        symbol, constant = _BINARY[rule]
        if (node != left or op.type != symbol or right.type != "decimal_integer_literal"
                or right.text.lower() not in (constant, constant + b"l")):
            return "keep:shape"
        if right.text.lower().endswith(b"l"):
            promoted = 64
        if symbol == "*":
            lo, hi = 2 * lo, 2 * hi
        else:
            delta = 1 if symbol == "+" else -1
            lo, hi = lo + delta, hi + delta

    # Both the promoted operation and an immediate cast must fit. A wider
    # result type cannot undo an earlier wrap in a narrower operation.
    if cast := _cast(expr):
        target = _width(cast)
        if not target or _cast(cast):
            return "keep:shape"
        promoted = min(promoted, target)
    return "drop:fits-result" if _fits(lo, hi, promoted) else "keep:result-range"


def _update(rule: str, node: Node, bits: int, lo: int, hi: int, fact: dict) -> str:
    # For a standalone update the engine records the *written* value at V.
    # Require the matching definition, then check whether reversing that
    # update could cross a signed endpoint. Nested updates are left alone.
    expr = node.parent
    stmt = expr.parent
    token = "++" if rule == "op-increment" else "--"
    if (expr.type != "update_expression" or not stmt or stmt.type != "expression_statement"
            or not any(c.type == token for c in expr.children)):
        return "keep:shape"
    span = {"start": stmt.start_byte, "end": stmt.end_byte}
    if not any(step.get("role") == "definition" and step.get("byteOffset") == span
               for step in fact.get("evidence", ())):
        return "keep:unknown-update"
    delta = 1 if token == "++" else -1
    return "drop:no-wrap" if _fits(lo - delta, hi - delta, bits) else "keep:possible-wrap"


def _size(init: Node | None) -> Node | None:
    """The sole size expression in new int[...]."""
    if (not init or init.type != "array_creation_expression" or _width(init) != 32
            or init.child_by_field_name("value") is not None):
        return None
    sizes = [c for c in init.named_children if c.type in {"dimensions_expr", "dimensions"}]
    if len(sizes) != 1 or sizes[0].type != "dimensions_expr":
        return None
    args = [c for c in sizes[0].named_children if not c.is_extra]
    return args[0] if len(args) == 1 else None


def positive_size_guard(node: Node) -> bool:
    """Require a direct positive-length check distinct from the value proof.

    A positive length at one execution point says nothing about whether the
    validation admits zero. Limit this proof to a single, direct assignment
    in the then branch. All complex conditions and intervening writes defer.
    """
    if node.type != "identifier" or node.parent is None:
        return False
    creation = node.parent.parent
    if _size(creation) != node:
        return False
    assign = creation.parent
    if assign is None or assign.type != "assignment_expression":
        return False
    dest, operator = (assign.child_by_field_name(f) for f in ("left", "operator"))
    if (assign.child_by_field_name("right") != creation
            or not dest or dest.type != "identifier" or not operator or operator.type != "="):
        return False
    stmt = assign.parent
    if stmt is None or stmt.type != "expression_statement":
        return False
    branch = stmt
    if stmt.parent and stmt.parent.type == "block":
        branch = stmt.parent
        if [n for n in branch.named_children if not n.is_extra] != [stmt]:
            return False
    control = branch.parent
    if (not control or control.type != "if_statement"
            or control.child_by_field_name("consequence") != branch):
        return False
    test = control.child_by_field_name("condition")
    while test and test.type == "parenthesized_expression":
        items = [n for n in test.named_children if not n.is_extra]
        test = items[0] if len(items) == 1 else None
    if not test or test.type != "binary_expression":
        return False
    left, op, right = (test.child_by_field_name(f) for f in ("left", "operator", "right"))
    if not left or not op or not right:
        return False
    if left.type == "identifier" and left.text == node.text:
        return (op.type, right.text) in {(">", b"0"), (">=", b"1")}
    if right.type == "identifier" and right.text == node.text:
        return (op.type, left.text) in {("<", b"0"), ("<=", b"1")}
    return False


def _length(bindings: Bindings, node: Node) -> int | None:
    access = node.parent
    array = access.child_by_field_name("array")
    if (access.type != "array_access" or access.child_by_field_name("index") != node
            or not array or array.type != "identifier"):
        return None
    # The array reference must have a unique dominating initializer. Element
    # assignments do not change the length, but rebinding the array can.
    init = bindings.initializer(array)
    if not init:
        return None
    decl = bindings.declaration(array).parent
    typ = decl.parent.child_by_field_name("type")
    dims = decl.child_by_field_name("dimensions")
    if typ and typ.type == "array_type" and not dims:
        dims, typ = typ.child_by_field_name("dimensions"), typ.child_by_field_name("element")
    if not typ or typ.text != b"int" or not dims or sum(c.type == "[" for c in dims.children) != 1:
        return None
    if init.type == "array_creation_expression":
        if _width(init) != 32:
            return None
        value = init.child_by_field_name("value")
        if value is None:
            size = _size(init)
            if size and size.type == "decimal_integer_literal":
                token = size.text
                if len(token) <= 10 and token.isdigit() and int(token) < 1 << 31:
                    return int(token)
            return None
        init = value
    if init.type == "array_initializer":
        return sum(not child.is_extra for child in init.named_children)
    return None


def disposition(rule_id: str, node: Node, facts: dict) -> str:
    """Decide one exact identifier use, independently of names and labels."""
    if rule_id not in RULE_IDS:
        raise ValueError("unsupported arithmetic exercise")
    if rule_id == "op-floating":
        # Floating point division and remainder are a separate stratum.
        return "keep:floating"
    if node is None or node.type != "identifier" or not node.parent:
        return "keep:shape"
    method = enclosing(node)
    if method is None or method.type != "method_declaration":
        return "keep:scope"
    bindings = Bindings(method, "java")
    bits = _declared(bindings, node)
    if bindings.issues or not bits:
        return "keep:type"
    bounds = _bounds(facts, bits)
    if bounds is None:
        return "keep:unknown"
    lo, hi, fact = bounds
    if rule_id == "op-size":
        # Only the existence of element zero for a successfully created array.
        if bits != 32 or _size(node.parent.parent) != node:
            return "keep:array-shape"
        return "drop:positive-length" if lo > 0 else "keep:length-range"
    if rule_id == "op-index":
        length = _length(bindings, node)
        if bits > 32 or length is None:
            return "keep:array-shape"
        return "drop:in-bounds" if 0 <= lo <= hi < length else "keep:index-range"
    if rule_id == "op-narrow":
        cast = _cast(node)
        target = _width(cast) if cast else None
        if not target or target >= bits:
            return "keep:shape"
        return "drop:fits-cast" if _fits(lo, hi, target) else "keep:cast-range"
    if rule_id in {"op-increment", "op-decrement"}:
        return _update(rule_id, node, bits, lo, hi, fact)
    return _binary(rule_id, node, bindings, bits, lo, hi)
