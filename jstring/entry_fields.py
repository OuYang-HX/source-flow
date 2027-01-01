"""Opt-in Java class scalars appended to the enclosing method's formal slots."""
from .decision_errors import Exhausted, Unsupported
from .guards import _strip
from .model import children
from .symbols import _modifiers


def _require(ok):
    if not ok:
        raise Unsupported("expected stable Java class scalars at this entry")


def declared(method):
    owner = method.parent.parent
    _require(method.type == "method_declaration" and "static" in _modifiers(method)
             and owner.type == "class_declaration" and owner.parent.type == "program"
             and not owner.has_error and not owner.child_by_field_name("superclass")
             and not owner.child_by_field_name("interfaces"))
    if owner.descendant_count > 8192 or owner.end_byte - owner.start_byte > 262144:
        raise Exhausted("class input scope limit exceeded")
    fields = {}
    for item in children(method.parent):
        if item.type != "field_declaration":
            continue
        mods = _modifiers(item)
        if "static" not in mods:
            continue
        _require(not mods.intersection({"volatile", "final"})
                 and item.child_by_field_name("type").text in (b"int", b"boolean", b"String"))
        for decl in item.children_by_field_name("declarator"):
            name = decl.child_by_field_name("name")
            _require(name and not decl.child_by_field_name("dimensions")
                     and len(name.text) <= 128 and name.text not in fields)
            fields[name.text] = name
    _require(fields)
    if len(fields) > 8:
        raise Exhausted("class scalar input limit exceeded")
    # Keep the boundary unambiguous even for updates in another local
    # procedure. This is conservative about same-spelled shadowed writes.
    pending = [owner]
    while pending:
        node = pending.pop()
        if node.type in {"assignment_expression", "update_expression"}:
            lhs = (node.child_by_field_name("left") if node.type == "assignment_expression"
                   else next(iter(children(node)), None))
            _require(lhs)
            lhs = _strip(lhs)
            if lhs.type == "field_access":
                lhs = lhs.child_by_field_name("field")
            _require(lhs and (lhs.type != "identifier" or lhs.text not in fields))
        pending.extend(children(node))
    return fields


def read(query, node):
    if node.type not in {"identifier", "field_access"}:
        return None
    bindings = query.unit.ir.bindings
    if node.type == "identifier":
        if bindings.declaration(node) is not None:
            return None
        target = node
    else:
        receiver = node.child_by_field_name("object")
        if (not receiver or receiver.type != "identifier"
                or receiver.text != query.unit.node.parent.parent.child_by_field_name("name").text
                or bindings.declaration(receiver) is not None):
            return None
        target = node.child_by_field_name("field")
    if target and (decl := query.class_inputs.get(target.text)) is not None:
        return "read", [(decl, decl)]
    return None
