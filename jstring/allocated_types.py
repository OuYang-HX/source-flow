"""A closed Java allocation ancestry, validated in declaration namespaces."""
from __future__ import annotations

from .direct_calls import _require, parameters
from .indexed_types import declaration_type
from .model import children, text
from .object_paths import _Class, _field, _limit, _name, _visible
from .receiver_types import Classes
from .symbols import Owner, _modifiers

_CLASS = "expected a finite, unambiguous Java class hierarchy"
_DISPATCH = "unproved exact instance dispatch"
_OBJECT = {"clone", "equals", "finalize", "getClass", "hashCode", "notify", "notifyAll", "toString", "wait"}


class Hierarchy(Classes):
    visible = staticmethod(_visible)

    def __init__(self, query):
        super().__init__(query.index)
        self.query = query
        self.interfaces = {}
        self.checked_interfaces = set()
        self.signatures = {}
        self.groups = {}

    def declared(self, owner, hint):
        self.query.charge()
        return super().declared(owner, hint)

    def info(self, owner):
        _require(isinstance(owner, Owner), _CLASS)
        table = self.query.classes
        if owner.node not in table:
            _limit(len(table) < 32, "object type limit exceeded")
            node = owner.node
            self.query.charge(1 + _field(node, "body").named_child_count)
            _require(not node.has_error, _CLASS)
            file = self.query.flow.resolver._locations[node.parent]
            table[node] = _Class(file, owner, hierarchy=True)
        return table[owner.node]

    def contracts(self, owner):
        if owner not in self.interfaces:
            clause = owner.node.child_by_field_name("interfaces")
            hints = []
            if clause:
                parts = children(clause)
                _require(len(parts) == 1 and parts[0].type == "type_list", _CLASS)
                _limit(parts[0].named_child_count <= 4, "direct interface limit exceeded")
                hints = children(parts[0])
            result = tuple(self.declared(owner, h) for h in hints)
            _require(len(set(result)) == len(result), _CLASS)
            for interface in result:
                self.check_interface(interface)
            self.interfaces[owner] = result
        return self.interfaces[owner]

    def check_interface(self, interface):
        if interface not in self.checked_interfaces:
            node = interface.node
            _require(node.type == "interface_declaration" and not node.has_error
                     and not any(c.type == "extends_interfaces" for c in children(node)), _CLASS)
            body = _field(node, "body")
            _limit(body.descendant_count <= 1536, "interface declaration limit exceeded")
            self.query.charge(body.descendant_count)
            for item in children(body):
                _require(item.type == "method_declaration" and not item.child_by_field_name("body")
                         and not _modifiers(item).intersection({"private", "static", "default"}), _CLASS)
            self.checked_interfaces.add(interface)

    def lineage(self, owner):
        if owner not in self._chains:
            result, fields = [], set()
            current = owner
            while True:
                _limit(len(result) < 8, "allocation ancestry limit exceeded")
                _require(current not in result, _CLASS)
                self.contracts(current)
                own = self.info(current).fields.keys()
                _require(not fields.intersection(own), "hidden instance field")
                fields.update(own)
                _limit(len(fields) <= 32, "inherited field limit exceeded")
                result.append(current)
                clause = current.node.child_by_field_name("superclass")
                if not clause:
                    break
                hints = children(clause)
                _require(len(hints) == 1, _CLASS)
                current = self.declared(current, hints[0])
                _require(current.node.type == "class_declaration" and "final" not in _modifiers(current.node), _CLASS)
            self._chains[owner] = tuple(result)
        return self._chains[owner]

    def accepts(self, allocated, static):
        return any(static == c or static in self.contracts(c) for c in self.lineage(allocated))

    def descriptor(self, owner, method):
        if method not in self.signatures:
            def kind(hint):
                if hint.type in ("boolean_type", "integral_type", "void_type"):
                    return text(hint)
                return self.declared(owner, hint)
            params = parameters(method, "java", declaration=True)
            _limit(len(params) <= 16, "dispatch parameter limit exceeded")
            _require(not method.child_by_field_name("dimensions"), _DISPATCH)
            self.signatures[method] = (tuple(kind(declaration_type(p)) for p in params),
                                       kind(_field(method, "type")))
        return self.signatures[method]

    def single(self, owner, name):
        key = owner, name
        if key not in self.groups:
            rows = [m for m in children(_field(owner.node, "body"))
                    if m.type == "method_declaration" and _name(_field(m, "name")) == name]
            self.query.charge(1 + _field(owner.node, "body").named_child_count)
            _require(len(rows) <= 1, "ambiguous instance overload")
            self.groups[key] = rows[0] if rows else None
        return self.groups[key]

    def resolve(self, caller, static, allocated, name):
        _require(name not in _OBJECT and self.accepts(allocated, static), _DISPATCH)
        signature, target, surface = None, None, None
        for owner in self.lineage(allocated):
            for source in (owner, *self.contracts(owner)):
                method = self.single(source, name)
                if not method:
                    continue
                mods = _modifiers(method)
                _require(not mods.intersection({"native", "synchronized", "static", "private"}), _DISPATCH)
                description = self.descriptor(source, method)
                _require(signature is None or description == signature, "unproved override signature")
                signature = description
                if source == owner:
                    if target is not None:
                        _require("final" not in mods and "public" in mods, _DISPATCH)
                    if target is None:
                        _require(method.child_by_field_name("body") and "abstract" not in mods, _DISPATCH)
                        target = owner, method
                    if surface is None and static.node.type == "class_declaration" and owner in self.lineage(static):
                        surface = source, method
                elif source == static:
                    surface = source, method
        _require(target is not None and surface is not None, _DISPATCH)
        if surface[0].node.type == "class_declaration":
            self.visible(caller, *surface)
        else:
            _require("public" in _modifiers(target[1]), _DISPATCH)
        return target[0], target[1], signature[0]
