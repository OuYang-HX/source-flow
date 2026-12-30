"""Bounded Java constant expressions for conditional numeric promotion only.

A missing proof is different from a proven nonconstant expression. Returning
None asserts nonconstancy. Unsupported syntax raises Unresolved instead.
"""
from __future__ import annotations

from .conversions import _JAVA, _literal
from .direct_calls import Unresolved
from .integer_storage import _EXTRA, _SHIFTS, _operation
from .java_literals import character, floating_cast
from .predicates import declared, parts
from .structure import enclosing
from .symbols import _modifiers


def _convert(token, value):
    typ = _JAVA[token]
    return token, (value-typ.lower) % (1 << typ.bits) + typ.lower


def conditional_type(a, b, known):
    """JLS 15.25. Only a constant int operand can justify narrowing."""
    if a==b:
        return a
    if "long" in (a,b):
        return "long"
    if "int" not in (a,b):
        return "short" if {a,b}=={"byte","short"} else "int"
    if known is not None and known[0]!="int":
        raise Unresolved("inconsistent constant type")
    other = b if a=="int" else a
    typ = _JAVA[other]
    return other if known and typ.lower<=known[1]<=typ.upper else "int"


def _flag(query, node, depth):
    query._step(depth)
    if node.child_count>16 or node.end_byte-node.start_byte>2048:
        raise Unresolved("large constant condition")
    if node.type in {"true","false"}:
        return node.type=="true"
    if node.type in {"identifier","method_invocation","assignment_expression"}:
        if node.type=="identifier":
            symbols = query.owner._locals(enclosing(node),"java")
            slot = symbols.declaration(node)
            if slot is None or symbols.issues:
                raise Unresolved("unresolved boolean binding")
            if slot.parent.type!="formal_parameter":
                decl = slot.parent.parent
                if not decl or decl.type!="local_variable_declaration":
                    raise Unresolved("unknown boolean constant")
                if "final" in _modifiers(decl):
                    value = symbols.initializer(node)
                    if value is None:
                        raise Unresolved("missing final boolean initializer")
                    return _flag(query,value,depth+1)
        return None
    args = parts(node)
    if node.type=="parenthesized_expression" and len(args)==3:
        return _flag(query,args[1],depth+1)
    if node.type=="unary_expression" and len(args)==2 and args[0].type=="!":
        value = _flag(query,args[1],depth+1)
        return None if value is None else not value
    if node.type=="binary_expression" and len(args)==3:
        import operator
        op = args[1].type
        logical = {"&&":operator.and_,"||":operator.or_,"&":operator.and_,"|":operator.or_,"^":operator.xor}
        if op in logical:
            a,b = (_flag(query,n,depth+1) for n in args[::2])
            return None if a is None or b is None else logical[op](a,b)
        comparisons = {"<":operator.lt,"<=":operator.le,">":operator.gt,">=":operator.ge,
                       "==":operator.eq,"!=":operator.ne}
        if op in comparisons:
            a,b = (integral(query,n,depth+1) for n in args[::2])
            return None if a is None or b is None else comparisons[op](a[1],b[1])
    raise Unresolved("unsupported boolean constant")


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
        return "char",character(node)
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
            number = floating_cast(arg,hint.text.decode(),query,depth+1)
            if number is not None:
                return _convert(hint.text.decode(),number)
            item = integral(query,arg,depth+1)
            return _convert(hint.text.decode(),item[1]) if item else None
    if kind == "ternary_expression":
        fields = [node.child_by_field_name(f) for f in ("condition","consequence","alternative")]
        if not all(fields):
            raise Unresolved("incomplete constant conditional")
        condition = _flag(query,fields[0],depth+1)
        if condition is None:
            return None
        a,b = (integral(query,n,depth+1) for n in fields[1:])
        if a is None or b is None:
            return None
        token = conditional_type(a[0],b[0],a if a[0]=="int" else b)
        return _convert(token,a[1] if condition else b[1])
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
