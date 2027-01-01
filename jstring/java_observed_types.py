"""Dispatch on proved Java allocations with explicit, finite declaration chains."""
from weakref import proxy

from .allocated_types import Hierarchy
from .completion_heap import Completion, _BANNED
from .direct_calls import _require
from .java_transfers import Raised
from .model import children, text
from .object_paths import _NULL, _REFS, _field, _limit
from .symbols import Owner, _modifiers


class TraceHierarchy(Hierarchy):
    def info(self, owner):
        return self.query.metadata(owner)

    def visible(self, caller, owner, method):
        self.query.visible(caller, owner, method)

    def declared(self, owner, hint):
        self.query.charge()
        _require(hint.type in ("type_identifier", "scoped_type_identifier")
                 and hint.end_byte - hint.start_byte <= 256 and text(hint) == hint.text.decode(),
                 "unproved hierarchy type")
        result = self.index.declared_type(owner, text(hint))
        if isinstance(result, Owner):
            _require(not result.node.child_by_field_name("type_parameters"), "unproved generic type")
            return result
        if hint.parent.type in ("formal_parameter", "method_declaration"):
            if text(hint) in ("Object", "java.lang.Object"):
                entry = self.index.base.external_type(self.index.top(owner), text(hint), "java.lang.Object")
                if entry and entry[0] == "java.lang.Object":
                    return entry[0]
        _require(False, "unresolved hierarchy type")

    def lineage(self, owner):
        if owner in self._chains:
            return self._chains[owner]
        chain = super().lineage(owner)
        for source in chain[1:]:
            info = self.info(source)
            _require((not info.enclosing or "static" in _modifiers(source.node)) and not info.constructors
                     and not info.shared and not info.initializers and all(v is None for _, _, v in info.fields.values()),
                     "unsupported superclass construction")
        return chain

    def declaring(self, owner, name, method=False):
        for source in self.lineage(owner):
            info = self.info(source)
            if (name in info.methods if method else name in info.fields or name in info.shared):
                return info
        return None


class ObservedTypes:
    hierarchy_enabled = True
    handled_bindings = Completion.handled_bindings | {"unsupported binding construct: instanceof_expression"}
    banned = _BANNED - {"cast_expression", "instanceof_expression"}

    def __init__(self, flow):
        super().__init__(flow)
        self.hierarchy = TraceHierarchy(proxy(self))

    def allocated_fields(self, info):
        _require("abstract" not in _modifiers(info.owner.node), "abstract object allocation")
        chain = self.hierarchy.lineage(info.owner)
        if len(chain) == 1:
            return info.fields
        return {name: slot for owner in reversed(chain) for name, slot in self.metadata(owner).fields.items()}

    def dispatch(self, frame, node, depth, static, ref):
        _require(ref in self.heap, "unproved method receiver")
        info = self.heap[ref][0]
        if (static != info.owner or len(self.hierarchy.lineage(info.owner)) > 1
                or self.hierarchy.contracts(info.owner)):
            name = text(_field(node, "name"))
            owner, _, _ = self.hierarchy.resolve(frame.owner, static, info.owner, name)
            info = self.metadata(owner)
        return self.call_member(frame, node, depth, info, ref)

    def expr(self, frame, node, depth=0):
        if node.type not in ("cast_expression", "instanceof_expression"):
            return super().expr(frame, node, depth)
        self.charge()
        _limit(depth <= 24 and node.child_count <= 16, "type test limit exceeded")
        cast = node.type == "cast_expression"
        value = _field(node, "value" if cast else "left")
        hint = _field(node, "type" if cast else "right")
        _require(children(node) == ([hint, value] if cast else [value, hint]),
                 "unsupported type test or pattern")
        target = None if self.is_object(frame, hint) else self.hierarchy.declared(frame.owner, hint)
        ref = self.expr(frame, value, depth + 1)
        if ref is _NULL:
            return ref if cast else False
        _require(isinstance(ref, _REFS) and (target is None or ref in self.heap), "unknown type test input")
        matches = target is None or self.hierarchy.accepts(self.heap[ref][0].owner, target)
        if not cast:
            return matches
        if not matches:
            raise Raised("ClassCastException", node)
        return ref
