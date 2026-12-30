"""Bounded Java constant expressions for conditional numeric promotion only.

A missing proof is different from a proven nonconstant expression. Returning
None asserts nonconstancy. Unsupported syntax raises Unresolved instead.
"""
from __future__ import annotations

from .conversions import _JAVA, _literal
from .direct_calls import Unresolved
from .integer_storage import _EXTRA, _SHIFTS, _operation
from .predicates import declared, parts
from .structure import enclosing
from .symbols import _modifiers


def _convert(token, value):
    typ = _JAVA[token]
    return token, (value-typ.lower) % (1 << typ.bits) + typ.lower


def integral(query, node, depth=0):
    """JLS 4.12.4 and 15.29, restricted to primitive integral expressions."""
    query._step(depth)
    if node.child_count > 16 or node.end_byte-node.start_byte > 2048:
        raise Unresolved("excessive constant expression")
    kind = node.type
    if kind.endswith("_integer_literal"):
        try:
            n = _literal("java",node,False)
            return n.typ.name, n.spans[0][0]
        except ValueError:
            raise Unresolved("unsupported integer constant") from None
    if kind == "character_literal":
        token = node.text.decode()
        if len(token)==3 and ord(token[1]) < 65536 and token[1] != "\\":
            return "char", ord(token[1])
    if kind in {"method_invocation", "assignment_expression", "update_expression"}:
        return None
    if kind == "identifier":
        symbols = query.owner._locals(enclosing(node), "java")
        slot = symbols.declaration(node)
        if symbols.issues or slot is None:
            raise Unresolved("unresolved constant binding")
        if slot.parent.type == "formal_parameter":
            return None
        group = slot.parent.parent
        if group and group.type == "local_variable_declaration" and group.child_count <= 32:
            if "final" not in _modifiers(group):
                return None
            definition = symbols.initializer(node)
            token = declared(slot, "java", storage=True)
            if token in _JAVA and definition:
                previous = integral(query,definition,depth+1)
                if previous is None:
                    return None
                return _convert(token,previous[1])
    if kind == "parenthesized_expression":
        args = parts(node)
        if len(args) == 3 and args[0].type == "(" and args[2].type == ")":
            return integral(query,args[1],depth+1)
    if kind == "cast_expression":
        hint, arg = (node.child_by_field_name(key) for key in ("type","value"))
        if arg and hint and hint.type == "integral_type" and hint.text.decode() in _JAVA:
            item = integral(query,arg,depth+1)
            return _convert(hint.text.decode(),item[1]) if item else None
    if kind == "unary_expression":
        args = parts(node)
        if len(args)==2 and args[0].type in {"+","-","~"}:
            op, arg = args[0].type, args[1]
            if op == "-" and arg.type == "decimal_integer_literal":
                try:
                    n = _literal("java",arg,True)
                    return n.typ.name, n.spans[0][0]
                except ValueError:
                    raise Unresolved("unsupported negated literal") from None
            item = integral(query,arg,depth+1)
            if item is None:
                return None
            token, value = item
            return _convert("long" if token=="long" else "int",
                            -value if op=="-" else ~value if op=="~" else value)
    if kind == "binary_expression":
        args = parts(node)
        if len(args)==3 and args[1].type in _EXTRA:
            op = args[1].type
            a,b = (integral(query,v,depth+1) for v in (args[0],args[2]))
            if a is None or b is None:
                return None
            if op in {"/","%"} and not b[1]:
                raise Unresolved("no normally completing constant")
            wide = a[0]=="long" or (op not in _SHIFTS and b[0]=="long")
            return ("long" if wide else "int"), _operation(op,a[1],b[1],64 if wide else 32)
    raise Unresolved("unknown constant expression status")
