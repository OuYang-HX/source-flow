"""Closed Java object paths with lexical member classes and assigned static slots."""
from .arguments import _at
from .decision_errors import Exhausted, Unsupported
from .direct_calls import IndexLimit, Unresolved, _require, arguments
from .member_owners import Layout, Owners, parent
from .model import children, text
from .object_paths import (_Capacity, _Query, _REFS, _base, _field, _limit, _name, _visible)
from .structure import SyntaxIndexExhausted
from .symbols import Owner, _modifiers
from .typed_calls import TypedCalls

_BUILTINS = {"clone", "equals", "finalize", "getClass", "hashCode", "notify",
             "notifyAll", "toString", "wait"}


class Members(_Query):
    initialize_statics = False
    hierarchy_enabled = False

    def __init__(self, flow):
        super().__init__(flow, None)
        self.index = Owners(self, self.index, hierarchy=self.hierarchy_enabled)
        self.mask = -1
        self.enclosures, self.static_sites = [], {}

    def metadata(self, owner):
        _require(isinstance(owner, Owner), "unknown member type")
        if owner.node not in self.classes:
            _limit(len(self.classes) < 32, "object type limit exceeded")
            self.charge(1 + _field(owner.node, "body").named_child_count)
            root = self.index.top(owner).node.parent
            self.classes[owner.node] = Layout(self.flow.resolver._locations[root], owner,
                                              initialize=self.initialize_statics, hierarchy=self.hierarchy_enabled)
        return self.classes[owner.node]

    def run(self, file, method, actuals, receiver, context, *, selected=None):
        if selected is not None:
            # Rebuild per-path stores even when the same declaration or
            # allocation site was reached for a previous Boolean row.
            self.shared, self.outers = {}, {}
            self.mask += 1
        return super().run(file, method, actuals, receiver, context, selected=selected)

    def external_write(self, info, node, target):
        key = _name(target)
        if key in info.shared:
            return True
        if "static" in _modifiers(node):
            return False
        if key in info.fields:
            return True
        if info.enclosing is not None:
            outer = self.metadata(self.index.top(info.owner))
            return key in outer.fields or key in outer.shared
        return False

    def visible(self, source, owner, member):
        if self.index.top(source) != self.index.top(owner):
            _visible(source, owner, member)

    def implicit_outer(self, frame, enclosing):
        if frame.owner.node == enclosing:
            return frame.receiver
        outer = self.outers.get(frame.receiver)
        _require(outer is not None, "unknown enclosing instance")
        return outer

    def allocate(self, frame, node, depth):
        hint, params = _field(node, "type"), _field(node, "arguments")
        items = children(node)
        _require(hint.type == "type_identifier" and (items == [hint, params] or
                 len(items) == 3 and items[1:] == [hint, params]), "unsupported member allocation")
        _require(hint.end_byte - hint.start_byte <= 256 and text(hint) == hint.text.decode(),
                 "expected a simple class name")
        spelling = text(hint)
        outer = None
        if len(items) == 3:
            outer = self.expr(frame, items[0], depth + 1)
            _require(isinstance(outer, _REFS) and outer in self.heap, "unknown enclosing receiver")
            target = self.index.members(self.heap[outer][0].owner).get(spelling)
        else:
            target = self.index.declared_type(frame.owner, spelling)
        info = self.metadata(target)
        inner = info.enclosing is not None and "static" not in _modifiers(info.owner.node)
        if inner:
            if outer is None:
                _require(frame.unit is not None and "static" not in _modifiers(frame.unit.node),
                         "no implicit enclosing receiver")
                outer = self.implicit_outer(frame, info.enclosing)
            if outer is not None:
                _require(self.heap[outer][0].owner.node == info.enclosing, "incompatible enclosing class")
            self.outers[self.address(frame, node)] = outer
        else:
            _require(outer is None, "unexpected enclosing instance")
        args = children(params)
        ctor = info.constructor(len(args))
        self.visible(frame.owner, info.owner, ctor or info.owner.node)
        ref = self.materialize(frame, node, depth, info, args, ctor)
        if inner:
            _limit(len(self.enclosures) < 256, "enclosing instance evidence limit exceeded")
            self.enclosures.append(dict(mask=self.mask, allocation=self.allocations[ref][0],
                                        outer=None if outer is None else self.allocations[outer][0]))
        return ref

    def expr(self, frame, node, depth=0):
        if node.type == "field_access" and _field(node, "field").type == "this":
            self.charge()
            owner = self.index.top(frame.owner)
            base = _field(node, "object")
            outer = self.outers.get(frame.receiver)
            _require(base.type == "identifier" and not frame.binding(base)
                     and base.text == _field(owner.node, "name").text and outer in self.heap,
                     "unknown qualified this")
            return outer
        if (node.type == "identifier" and node.parent.type == "field_access"
                and node == node.parent.child_by_field_name("object") and not frame.binding(node)):
            info = self.metadata(frame.owner)
            key = _name(node)
            if key not in info.fields and key not in info.shared:
                for owner in (frame.owner, self.index.top(frame.owner)):
                    if key == _name(_field(owner.node, "name")):
                        self.charge()
                        return owner
        return super().expr(frame, node, depth)

    def member(self, frame, base, name, site, *, store=False):
        key = _name(name)
        implicit = name == site
        if isinstance(base, Owner):
            info = self.metadata(base)
        elif implicit:
            info = self.metadata(frame.owner)
            if key not in info.fields and key not in info.shared and info.enclosing is not None:
                info = self.metadata(self.index.top(frame.owner))
                base = self.outers.get(base)
        else:
            _require(isinstance(base, _REFS) and base in self.heap, "unknown field receiver")
            info = self.heap[base][0]
        if key in info.shared:
            _require(implicit or isinstance(base, Owner), "access shared storage by its owner")
            values = self.shared.setdefault(info.owner, {})
            _require(store or key in values, "static slot not yet assigned on this path")
            decl, kind, _ = info.shared[key]
            self.static_sites[frame.file, site, info.file, decl, store] = None
        else:
            _require(isinstance(base, _REFS) and base in self.heap and self.heap[base][0] == info
                     and key in info.fields, "unproved instance field")
            values = self.heap[base][1]
            decl, kind, _ = info.fields[key]
            if "final" in _modifiers(decl.parent.parent):
                _require(not store or frame.unit and frame.unit.node.type == "constructor_declaration"
                         and base == frame.receiver, "unsupported final field write")
        member = decl.parent.parent
        self.visible(frame.owner, info.owner, member)
        self.declarations[site] = info.file, member
        self.fields[frame.file, site, info.file, decl, store] = None
        _limit(len(self.fields) <= 128, "field evidence limit exceeded")
        return values, key, kind

    def invoke(self, frame, node, depth):
        base = node.child_by_field_name("object")
        if base is None or (base.type == "identifier" and not frame.binding(base)):
            # Only top-level resolution can consume an external static call.
            _require(parent(frame.owner.node) is None, "unconfirmed implicit member call")
            return super().invoke(frame, node, depth)
        _require(base.type in ("this", "identifier"), "expected a direct local receiver")
        ref = self.expr(frame, base, depth+1)
        _require(isinstance(ref, _REFS) and ref in self.heap, "unproved method receiver")
        return self.call_member(frame, node, depth, self.heap[ref][0], ref)

    def call_member(self, frame, node, depth, info, ref):
        """Execute a single resolved member, in Java argument evaluation order."""
        name = _name(_field(node, "name"))
        methods = info.methods.get(name, ())
        _require(name not in _BUILTINS and len(methods) == 1, "ambiguous or inherited member method")
        method, = methods
        _require(("static" in _modifiers(method)) == (ref is None)
                 and not method.child_by_field_name("type_parameters"), "unexpected member dispatch")
        self.visible(frame.owner if ref is not None else self.index.top(frame.owner), info.owner, method)
        args = arguments(node, "java")
        params = self.method(info.file, method)[2]
        _require(len(args) == len(params), "unsupported member argument count")
        context = self.context(frame, node)
        actuals = [self.expr(frame, n, depth+1) for n in args]
        self.declarations[node] = info.file, method
        self.link(frame.file, node, info.file, method)
        return self.run(info.file, method, actuals, ref, context)


def describe(flow, file, node, unit, *, contract):
    result = dict(_base(node), scope=contract, status="unsupported")
    try:
        _require(unit and unit.lang == "java" and isinstance(flow.resolver, TypedCalls),
                 "expected a Java object observation")
        query = Members(flow)
        answer = query.describe(file, node, unit)
        answer.update(status="solved", scope=contract, enclosures=query.enclosures,
                      sharedFields=[dict(site=_at(f, n), declaration=_at(t, d), kind="write" if w else "read")
                                    for f, n, t, d, w in query.static_sites])
        answer["assumptions"].append("one lexical member level, only explicitly assigned class storage, "
                                     "no hidden initialization, external writes or inheritance")
        return answer
    except (IndexLimit, _Capacity, SyntaxIndexExhausted, Exhausted, RecursionError) as exc:
        result.update(status="exhausted", reasons=[str(exc) or "member heap limit exceeded"])
    except (Unsupported, Unresolved) as exc:
        result.update(reasons=[str(exc) or "unresolved member heap"])
    return result
