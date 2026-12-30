"""Allow only local integer writes inside fully understood Java expressions."""
from __future__ import annotations

from .ir import Instructions, _parts, _side_effect
from .object_syntax import Action, _declare
from .predicates import JAVA_STORAGE, declared

_LEAVES = {"identifier", "character_literal", "true", "false", "integral_type",
           "decimal_integer_literal", "binary_integer_literal", "octal_integer_literal",
           "hex_integer_literal"}
_NODES = {"binary_expression", "unary_expression", "cast_expression", "parenthesized_expression",
          "ternary_expression", "update_expression", "assignment_expression"}
_SUPPORTED = {"=", "+=", "-=", "*=", "/=", "%=", "&=", "|=", "^=", "<<=", ">>=", ">>>="}


def target(node):
    if node.type == "assignment_expression":
        return node.child_by_field_name("left")
    children = _parts(node)
    return children[0] if len(children) == 1 else None


def _embedded(node, kind, bindings, *, calls=False, fresh=False):
    # Do not resume an interrupted evaluation with a partial assignment.
    if node.has_error or node.descendant_count > 256 or node.end_byte-node.start_byte > 4096:
        return None
    if kind == "return" and node.type == "return_statement":
        parts = _parts(node)
        if len(parts) != 1:
            return None
        actions = (Action("return", value=parts[0]),)
    elif kind == "statement" and node.type == "local_variable_declaration":
        actions = _declare(node, "java")
        if any(a.kind != "bind" for a in actions):
            return None
    elif kind == "statement" and node.type == "expression_statement":
        parts = _parts(node)
        if len(parts) != 1 or (parts[0].type != "assignment_expression"
                               and not (calls and parts[0].type == "method_invocation")):
            return None
        actions = (Action("expr", value=parts[0]),)
    else:
        return None

    writes, work = set(), [a.value for a in actions if a.value]
    while work:
        item = work.pop()
        form = item.type
        if form in _LEAVES:
            continue
        if calls and form == "method_invocation":
            # Only simple names may precede the argument list. Do not
            # silently discard evaluation of a computed receiver.
            receiver = item.child_by_field_name("object")
            args = item.child_by_field_name("arguments")
            if fresh and receiver and receiver.type == "object_creation_expression":
                # This mode is restricted to the allocation-aware flow.
                # Receiver proof and dispatch still happen at the call.
                hint = receiver.child_by_field_name("type")
                values = receiver.child_by_field_name("arguments")
                if (not hint or hint.type != "type_identifier" or not values or _parts(values)
                        or _parts(receiver) != [hint, values]):
                    return None
            elif receiver and receiver.type not in {"identifier", "this"}:
                return None
            if (item.child_by_field_name("type_arguments") or args is None
                    or args.named_child_count > 16 or item.child_count > 12):
                return None
            work.extend(_parts(args))
            continue
        if form not in _NODES or item.child_count > 16:
            return None
        if form in {"assignment_expression", "update_expression"}:
            site = target(item)
            if not site or site.type != "identifier":
                return None
            decl = bindings.declaration(site)
            if not decl or declared(decl, "java", storage=True) not in JAVA_STORAGE:
                return None
            if form == "assignment_expression":
                op = item.child_by_field_name("operator")
                if not op or op.type not in _SUPPORTED:
                    return None
            writes.add(site)
        elif form == "ternary_expression":
            guard = item.child_by_field_name("condition")
            if not guard or _side_effect(guard):
                return None
        elif form == "binary_expression":
            op = item.child_by_field_name("operator")
            if not op or op.type in {"&&", "||"} and _side_effect(item):
                return None
        elif form == "cast_expression":
            hint = item.child_by_field_name("type")
            if not hint or hint.type != "integral_type":
                return None
        work.extend(_parts(item))
    return (actions, writes) if writes else None


def instructions(unit):
    base = unit.ir
    if not base.reasons or base.lang != "java" or base.graph is not unit.cfg:
        return base
    if "_integer_ir" not in unit.__dict__:
        # Normal lowering remains the only graph available to other facts.
        # Even this graph still has to pass all binding and coverage checks.
        if any(e["kind"] == "exception" for e in base.edges):
            return base
        unit._integer_ir = Instructions(unit, embedded=_embedded)
    return unit._integer_ir
