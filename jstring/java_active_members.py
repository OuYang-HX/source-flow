"""Active use and expression receivers in closed Java observation traces."""
from . import java_transfers
from .direct_calls import _require
from .java_heap_steps import _declared
from .model import children, text
from .object_paths import _Frame, _NULL, _NUMBER, _REFS, _field, _limit, _name, _stored
from .symbols import Owner, _modifiers


class ActiveMembers:
    initialize_statics = True

    def initialize(self, info):
        # A recursive use from the same trace sees the default values and the
        # prefix already assigned. No state survives a Boolean input row.
        if info.owner in self.shared:
            return
        self.hierarchy.lineage(info.owner)
        self.slots += len(info.shared)
        _limit(self.slots <= 64, "static storage limit exceeded")
        self.charge(len(info.shared) + 1)
        values = self.shared[info.owner] = {
            k: _NULL if t == "reference" else False if t == "boolean_type" else _NUMBER
            for k, (_, t, _) in info.shared.items()}
        if not info.initializers:
            return
        frame = _Frame(info.file, info.owner, None, None, (), {})
        try:
            for key, node in info.initializers:
                if key is None:
                    items = children(node)
                    _require(len(items) == 1 and items[0].type == "block", "unsupported static block")
                    for stmt in children(items[0]):
                        _require(stmt.type == "expression_statement", "expected a simple static initializer")
                        self.simple(frame, stmt)
                else:
                    decl, kind, _ = info.shared[key]
                    # A folded constant variable may be used before active
                    # initialization. Do not simulate it as a mutable slot.
                    hint = _field(decl.parent.parent, "type")
                    _require("final" not in _modifiers(decl.parent.parent) or kind == "reference"
                             and hint.text not in (b"String", b"java.lang.String"),
                             "unproved constant initialization")
                    values[key] = _stored(kind, self.expr(frame, node))
                    self.static_sites[info.file, node, info.file, decl, True] = None
                    _limit(len(self.static_sites) <= 128, "class initialization evidence limit exceeded")
        except java_transfers.Raised:
            _require(False, "abrupt class initialization")

    def materialize(self, frame, node, depth, info, args, ctor):
        # A class instance creation is an active use before constructor arguments.
        self.initialize(info)
        return super().materialize(frame, node, depth, info, args, ctor)

    def run(self, file, method, actuals, receiver, context, *, selected=None):
        if receiver is None:
            # The call operation has evaluated the arguments at this point.
            self.initialize(self.method(file, method)[0])
        return super().run(file, method, actuals, receiver, context, selected=selected)

    def lexical(self, frame, name, *, method=False):
        info = self.metadata(frame.owner)
        local = self.hierarchy.declaring(frame.owner, name, method)
        if not local and info.enclosing is not None:
            top = self.index.top(frame.owner)
            return self.hierarchy.declaring(top, name, method) or self.metadata(top)
        return local or info

    def receiver_owner(self, frame, node):
        # Even a known heap value cannot introduce methods absent from the
        # static type of the receiver expression.
        for _ in range(24):
            if node.type != "parenthesized_expression":
                break
            node, = children(node)
        if node.type == "cast_expression":
            return self.hierarchy.declared(frame.owner, _field(node, "type"))
        if node.type == "this":
            return frame.owner
        if node.type == "field_access" and _field(node, "field").type == "this":
            return self.index.top(frame.owner)
        element = node.type == "array_access"
        if element:
            node = _field(node, "array")
        scope = frame.owner
        if node.type in ("object_creation_expression", "array_creation_expression"):
            _require(element == (node.type == "array_creation_expression"), "unproved receiver shape")
            hint = _field(node, "type")
        else:
            decl = frame.binding(node) if node.type == "identifier" else None
            if decl:
                source = _declared(decl)
            else:
                _require(node in self.declarations, "unproved receiver declaration")
                file, source = self.declarations[node]
                scope = self.index.owner(file, source)
                _require(isinstance(scope, Owner), "unproved receiver scope")
            hint = _field(source, "type")
            if element:
                _require(hint.type == "array_type", "expected a declared array")
                hint = _field(hint, "element")
        _require(hint.type in ("type_identifier", "scoped_type_identifier")
                 and hint.end_byte - hint.start_byte <= 256 and text(hint) == hint.text.decode(),
                 "unproved receiver class")
        owner = self.index.declared_type(scope, text(hint))
        _require(isinstance(owner, Owner), "unresolved receiver class")
        return owner

    def member(self, frame, base, name, site, *, store=False):
        if base in self.heap:
            dynamic = self.heap[base][0].owner
            static = frame.owner if name == site else self.receiver_owner(frame, _field(site, "object"))
            _require(static.node.type == "class_declaration" and self.hierarchy.accepts(dynamic, static),
                     "unproved field receiver type")
            if len(self.hierarchy.lineage(dynamic)) > 1:
                key = _name(name)
                source = self.hierarchy.declaring(static, key)
                if source and key in source.fields:
                    decl, kind, _ = source.fields[key]
                    member = decl.parent.parent
                    self.visible(frame.owner, source.owner, member)
                    _require(not store or "final" not in _modifiers(member), "unproved inherited field write")
                    self.declarations[site] = source.file, member
                    self.fields[frame.file, site, source.file, decl, store] = None
                    _limit(len(self.fields) <= 128, "field evidence limit exceeded")
                    return self.heap[base][1], key, kind
                _require(name == site and key not in self.heap[base][0].fields, "unproved inherited field")
        if name == site or isinstance(base, Owner):
            key = _name(name)
            info = self.lexical(frame, key) if name == site else self.metadata(base)
            if key in info.shared:
                decl = info.shared[key][0]
                _require(not store or "final" not in _modifiers(decl.parent.parent),
                         "unproved write to final static field")
                self.initialize(info)
        return super().member(frame, base, name, site, store=store)

    def qualifier_owner(self, frame, base):
        if base.type != "identifier" or frame.binding(base):
            return None
        key = _name(base)
        info = self.lexical(frame, key)
        if key in info.fields or key in info.shared:
            return None
        target = self.index.declared_type(frame.owner, key)
        if isinstance(target, Owner):
            _require(not self.index.base.static_competitor(self.index.top(frame.owner), key),
                     "shadowed type name")
            return target
        return None

    def expr(self, frame, node, depth=0):
        if (node.type == "identifier" and node.parent.type == "field_access"
                and node == node.parent.child_by_field_name("object")):
            owner = self.qualifier_owner(frame, node)
            if owner:
                self.charge()
                return owner
            # A field can have the same name as its declaring class.
            if not frame.binding(node):
                key = _name(node)
                info = self.lexical(frame, key)
                if key in info.fields or key in info.shared:
                    self.charge()
                    values, name, _ = self.member(frame, frame.receiver, node, node)
                    return values[name]
        return super().expr(frame, node, depth)

    def invoke(self, frame, node, depth):
        base = node.child_by_field_name("object")
        name = _name(_field(node, "name"))
        if base is None:
            info = self.lexical(frame, name, method=True)
            methods = info.methods.get(name, ())
            if len(methods) == 1:
                _require(not self.index.base.static_competitor(self.index.top(frame.owner), name),
                         "competing implicit methods")
                if "static" in _modifiers(methods[0]):
                    return self.call_member(frame, node, depth, info, None)
                if info.owner in self.hierarchy.lineage(frame.owner):
                    return self.dispatch(frame, node, depth, frame.owner, frame.receiver)
                return self.dispatch(frame, node, depth, info.owner, self.outers.get(frame.receiver))
            _require(not methods, "ambiguous implicit method")
            return super().invoke(frame, node, depth)
        if owner := self.qualifier_owner(frame, base):
            return self.call_member(frame, node, depth, self.metadata(owner), None)
        if name == "parseInt":
            parsed = self.parse_integer(frame, node)
            if parsed is not NotImplemented:
                return parsed
        ref = self.expr(frame, base, depth + 1)
        _require(isinstance(ref, _REFS) and ref in self.heap, "unproved method receiver")
        return self.dispatch(frame, node, depth, self.receiver_owner(frame, base), ref)
