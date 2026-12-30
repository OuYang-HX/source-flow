"""Resolve a Java field by the compile-time type of the primary (JLS 15.11.1)."""
from __future__ import annotations

from typing import NamedTuple

from tree_sitter import Node

from .direct_calls import Unresolved, _require
from .domain import Step
from .predicates import declared
from .symbols import Owner, _modifiers


class FieldSlot(NamedTuple):
    """The same instance can store fields with the same name in two classes."""
    declarator: Node
    storage: str
    definition: Step


def _primary(expr, bindings):
    # Preserve casts until field selection. The object interpreter independently
    # follows the underlying allocation. Removing casts here changes identity.
    path = []
    for _ in range(16):
        _require(expr is not None and expr.child_count <= 256, "unconfirmed field qualifier")
        if expr.type == "parenthesized_expression":
            expr = next((c for c in expr.named_children if not c.is_extra), None)
            continue
        if expr.type == "field_access":
            name = expr.child_by_field_name("field")
            _require(name and name.end_byte-name.start_byte <= 256 and b"\\" not in name.text,
                     "unknown field path")
            path.append(name.text.decode())
            expr = expr.child_by_field_name("object")
            continue
        if expr.type == "array_access":
            path.append(None)
            expr = expr.child_by_field_name("array")
            continue
        if expr.type in {"object_creation_expression", "cast_expression"}:
            return expr.child_by_field_name("type"), path
        _require(expr.type == "identifier", "expected a typed field qualifier")
        slot = bindings.declaration(expr)
        _require(slot and slot.end_byte <= expr.start_byte, "unresolved field qualifier")
        decl = slot.parent
        _require(not decl.child_by_field_name("dimensions"), "array qualifier")
        if decl.type == "formal_parameter":
            return decl.child_by_field_name("type"), path
        _require(decl.type == "variable_declarator" and decl.parent.type == "local_variable_declaration",
                 "not a local qualifier")
        hint = decl.parent.child_by_field_name("type")
        if not hint or hint.type != "type_identifier" or hint.text != b"var":
            return hint, path
        # Inference uses the initializer's type, even after a reassignment.
        expr = decl.child_by_field_name("value")
    raise Unresolved("field qualifier nesting limit exceeded")


class JavaFields:
    """Cache only facts obtained from the supplied snapshot's closed class index."""

    def __init__(self, resolver, *, storage_type=declared, plain_roots=False):
        self.storage_type = storage_type
        self.resolver = resolver
        self.plain_roots = plain_roots
        self.layouts = {}
        self.cache = {}
        self.members = {}
        self.classes = None

    def get(self, ref, key):
        if not isinstance(key, FieldSlot):
            return None
        if self.plain_roots:
            # Preserve the baseline state query's plain-root boundary. This
            # check can only veto a result. It never selects a declaration.
            origin = ref.file, ref.site
            if origin not in self.layouts:
                try:
                    eligible = self._plain(*origin)
                except Unresolved:
                    eligible = False
                if len(self.layouts) < 4096:
                    self.layouts[origin] = eligible
            else:
                eligible = self.layouts[origin]
            if not eligible:
                return None
        return key.storage, key.definition

    def _plain(self, file, site):
        decl = site.parent if site.type == "identifier" else site
        hint = decl.child_by_field_name("type")
        _require(hint and hint.type in {"type_identifier", "scoped_type_identifier"}
                 and hint.end_byte-hint.start_byte <= 256, "unknown field root")
        index = self.classes.index
        owner = index.owner(file, site)
        _require(isinstance(owner, Owner), "unknown field owner")
        if hint.type == "type_identifier" and (owner.node, hint.text.decode()) in index._nested:
            # _select independently verifies the nested member declaration.
            body = owner.node.child_by_field_name("body")
            _require(body and body.named_child_count <= 256, "nested class search limit")
            matches = [n for n in body.named_children if n.type == "class_declaration"
                       and n.child_by_field_name("name").text == hint.text]
            return (len(matches) == 1 and not matches[0].child_by_field_name("superclass")
                    and not matches[0].child_by_field_name("interfaces"))
        return self.classes.declared(owner, hint).node not in index._inherited

    def slot(self, flow, expr, key):
        flow.budget.spend(4)
        # This cache indexes syntactic access sites. Reads and writes through
        # aliases share a heap key only if they select the same declarator.
        entry = flow.file, expr
        if entry in self.cache:
            return self.cache[entry]
        try:
            selected = self._resolve(flow, expr, key)
        except Unresolved:
            selected = None
        if len(self.cache) < 4096:
            self.cache[entry] = selected
        return selected

    def _resolve(self, flow, expr, key):
        from .receiver_types import Classes
        hint, path = _primary(expr.child_by_field_name("object"), flow.ir.bindings)
        index = self.resolver._index("java")
        _require(not index._incomplete, "incomplete Java type context")
        caller = index.owner(flow.file, expr)
        _require(isinstance(caller, Owner) and not caller.node.child_by_field_name("type_parameters")
                 and caller._member and not caller._member.child_by_field_name("type_parameters"),
                 "unconfirmed enclosing type")
        if self.classes is None:
            self.classes = Classes(index)
        scope = caller
        for part in reversed(path):
            if part is None:
                _require(hint and hint.type == "array_type" and hint.end_byte-hint.start_byte <= 256
                         and (dims := hint.child_by_field_name("dimensions")) and dims.text == b"[]", "expected a flat array")
                hint = hint.child_by_field_name("element")
                continue
            field = self._select(caller, scope, hint, part)
            _require(field and field.storage == "reference", "unknown object field")
            # Each field's declared type is interpreted in its own source file,
            # even when the use site imports a different class with the same name.
            scope = index.owner(field.definition.file, field.declarator)
            _require(isinstance(scope, Owner), "unknown declaring scope")
            hint = field.definition.node.child_by_field_name("type")
        return self._select(caller, scope, hint, key)

    def _select(self, caller, scope, hint, key):
        _require(hint and hint.type in {"type_identifier", "scoped_type_identifier"}
                 and hint.end_byte - hint.start_byte <= 256, "unknown qualifier type")
        index = self.classes.index
        if hint.type == "type_identifier" and (scope.node, hint.text.decode()) in index._nested:
            # The top-level type index deliberately omits nested classes. Keep
            # plain immediate members separate from their top-level namesakes.
            body = scope.node.child_by_field_name("body")
            _require(scope == caller and body and body.named_child_count <= 256, "nested class search limit")
            matches = [n for n in body.named_children if n.type == "class_declaration"
                       and n.child_by_field_name("name").text == hint.text]
            _require(len(matches) == 1, "unresolved member class")
            cls, = matches
            _require(not cls.child_by_field_name("superclass") and not cls.child_by_field_name("interfaces"),
                     "unsupported nested inheritance")
            source = self.resolver._locations[scope.node.parent]
            return self._members(cls, source).get(key)

        target = self.classes.declared(scope, hint)
        for base in self.classes.chain(target):
            if (base.node, key) not in index._fields:
                continue
            # The nearest declaration hides every more distant declaration,
            # including when its modifiers or storage are unsupported.
            source = self.resolver._locations[base.node.parent]
            field = self._members(base.node, source).get(key)
            if not field or index._access(caller, base, _modifiers(field.definition.node)):
                return None
            return field
        return None

    def confirms(self, owner, file, key, declarator):
        """Validate a slot for the independent, non-inheriting object path model."""
        field = self._members(owner.node, file).get(key)
        return bool(field and field.declarator == declarator)

    def _members(self, cls, source):
        if cls in self.members:
            return self.members[cls]
        _require(cls.type == "class_declaration" and not cls.child_by_field_name("type_parameters"),
                 "unsupported field owner")
        fields = {}
        body = cls.child_by_field_name("body")
        _require(body and body.named_child_count <= 256 and body.descendant_count <= 12_000,
                 "field table limit exceeded")
        for member in body.named_children:
            if member.type != "field_declaration":
                continue
            for var in member.children_by_field_name("declarator"):
                name = var.child_by_field_name("name")
                _require(name and name.end_byte - name.start_byte <= 256, "invalid field name")
                token = name.text.decode()
                if token in fields or _modifiers(member) & {"static", "volatile", "final"}:
                    fields[token] = None
                else:
                    kind = self.storage_type(name, "java")
                    fields[token] = (FieldSlot(var, kind, Step(source, member, "field"))
                                     if kind != "unknown" else None)
        if len(self.members) < 4096:
            self.members[cls] = fields
        return fields
