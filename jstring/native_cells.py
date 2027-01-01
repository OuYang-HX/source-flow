"""Small, isolated native lowering for optional storage queries only.

The ordinary scalar IR must not start accepting stores implicitly. This
view uses a separate binding table and the existing embedded-lowering hook.
"""
from .bindings import Bindings
from .inspection import _Unit
from .ir import Instructions
from .model import children
from .object_syntax import Action
from .decision_errors import Exhausted
from .operand_cells import _number
from .typed_calls import TypedCalls

_C = {"c", "cpp"}


def _declarator(node):
    if node.type != "declaration" or not (hint := node.child_by_field_name("type")) or hint.text != b"int":
        return None
    decls = node.children_by_field_name("declarator")
    if len(decls) != 1 or decls[0].type != "init_declarator":
        return None
    body = decls[0].child_by_field_name("value")
    decl = decls[0].child_by_field_name("declarator")
    if not (body and body.type == "initializer_list" and decl and decl.type == "array_declarator"):
        return None
    name = decl.child_by_field_name("declarator")
    size = decl.child_by_field_name("size")
    if not name or name.type != "identifier" or not size or _number(size) is None:
        return None
    return decl, name, body


class _Bindings(Bindings):
    def _statement(self, node, scope):
        if node.type == "declaration" and (item := _declarator(node)):
            _, name, body = item
            self._declare(name, scope, node, body, eligible=False)
        else:
            super()._statement(node, scope)


class ArrayCalls(TypedCalls):
    # The same declaration test is used for shadowing and for element access.
    # Only call resolution changes here. A reference parameter still fails
    # the ordinary C++ by-value check.
    _storage_bindings = _Bindings


def _embedded(node, kind, bindings):
    if bindings.lang in _C and (item := _declarator(node)):
        _, name, body = item
        return (Action("bind", name, body),), ()
    if node.type != "expression_statement" or len(parts := children(node)) != 1:
        return None
    assignment = parts[0]
    if assignment.type != "assignment_expression" or not any(c.type == "=" for c in assignment.children):
        return None
    left = assignment.child_by_field_name("left")
    right = assignment.child_by_field_name("right")
    stores = {"field_expression"} if getattr(bindings, "records", None) else {"subscript_expression", "index_expression"}
    if not left or left.type not in stores or not right:
        return None
    return (Action("store", left, right),), ()


def view(query):
    origin = query.unit
    if origin.lang not in _C | {"rust", "go"}:
        return origin
    # Bound the specialized binding pass before allocating any tables.
    if origin.node.descendant_count > 4096 or origin.node.end_byte - origin.node.start_byte > 262144:
        raise Exhausted("indexed unit limit exceeded")
    if origin.lang == "go":
        return origin
    query.spend(1 + origin.node.descendant_count)
    scope = _Unit(origin.node, origin.lang)
    scope._cfg = origin.cfg
    if query.storage == "fields":
        from .native_records import FieldBindings, Records
        scope._bindings = FieldBindings(origin.node, origin.lang)
        scope._bindings.records = Records(query, origin)
    else:
        scope._bindings = _Bindings(origin.node, origin.lang) if origin.lang in _C else origin.bindings
    scope.ir = Instructions(scope, embedded=_embedded)
    return scope
