"""Opt-in object paths for fully identified Java allocations with simple inheritance."""
from __future__ import annotations

from .allocated_types import Hierarchy
from .decision_errors import Exhausted, Unsupported
from .direct_calls import IndexLimit, Unresolved, _require, arguments, parameters
from .domain import Address
from .indexed_types import declaration_type
from .model import children
from .object_paths import (_Cache, _Capacity, _Class, _Frame, _NULL, _NUMBER, _Query, _base, _field,
                           _kind, _limit, _name, _stored, _visible)
from .predicates import parts
from .structure import SyntaxIndexExhausted
from .symbols import Owner, _modifiers
from .typed_calls import TypedCalls

_ALLOCATION = "expected a plain allocation with a supplied concrete class"
_CTOR = "expected plain constructor forwarding and direct field assignments"
_VIEW = "expected a locally declared reference with a known allocated type"


class _Allocated(_Query):
    def __init__(self, flow, cache=None):
        super().__init__(flow, cache if cache is not None else _Cache())
        self.hierarchy = Hierarchy(self)

    def metadata(self, owner):
        _require(isinstance(owner, Owner), _VIEW)
        self.hierarchy.lineage(owner)
        return self.hierarchy.info(owner)

    def view(self, frame, base, ref):
        _require(isinstance(ref, Address) and ref in self.heap, _VIEW)
        if base is None or base.type == "this":
            _require(ref == frame.receiver, _VIEW)
            static = frame.owner
        else:
            _require(base.type == "identifier", _VIEW)
            decl = frame.binding(base)
            _require(decl is not None, _VIEW)
            static = self.hierarchy.declared(frame.owner, declaration_type(decl))
        _require(isinstance(self.heap[ref][0], _Class), _VIEW)
        allocated = self.heap[ref][0].owner
        _require(self.hierarchy.accepts(allocated, static), _VIEW)
        return allocated, static

    def member(self, frame, base, name, site, *, store=False):
        node = site.child_by_field_name("object") if site.type == "field_access" else None
        _, static = self.view(frame, node, base)
        key = _name(name)
        _require(static.node.type == "class_declaration", _VIEW)
        for source in self.hierarchy.lineage(static):
            info = self.metadata(source)
            if key not in info.fields:
                continue
            decl, kind, _ = info.fields[key]
            member = decl.parent.parent
            _visible(frame.owner, source, member)
            _require(not store or "final" not in _modifiers(member), "unproved final write")
            self.declarations[site] = info.file, member
            self.fields[frame.file, site, info.file, decl, store] = None
            _limit(len(self.fields) <= 128, "field evidence limit exceeded")
            return self.heap[base][1], key, kind
        raise Unresolved("no field on the declared receiver")

    def matches(self, expected, value):
        if isinstance(expected, Owner):
            _require(value is _NULL or isinstance(value, Address) and value in self.heap and
                     isinstance(self.heap[value][0], _Class) and
                     self.hierarchy.accepts(self.heap[value][0].owner, expected), _VIEW)
        else:
            _require((type(value) is bool if expected == "boolean" else value is _NUMBER), _VIEW)

    def invoke(self, frame, node, depth):
        base = node.child_by_field_name("object")
        if ((base is None and frame.receiver is None) or
                (base is not None and base.type == "identifier" and not frame.binding(base))):
            # Keep the ordinary static resolver for utility calls in the root.
            _require(frame.receiver is None, "ambiguous class or field receiver")
            return super().invoke(frame, node, depth)
        _require(not node.child_by_field_name("type_arguments"), _VIEW)
        receiver = frame.receiver if base is None else self.expr(frame, base, depth + 1)
        allocated, static = self.view(frame, base, receiver)
        context = self.context(frame, node)
        owner, method, signature = self.hierarchy.resolve(frame.owner, static, allocated,
                                                          _name(_field(node, "name")))
        args = arguments(node, "java")
        _require(len(signature) == len(args), _VIEW)
        file = self.metadata(owner).file
        self.link(frame.file, node, file, method)
        actual = [self.expr(frame, arg, depth + 1) for arg in args]
        for expected, value in zip(signature, actual, strict=True):
            self.matches(expected, value)
        self.declarations[node] = file, method
        return self.run(file, method, actual, receiver, context)

    def allocate(self, frame, node, depth):
        hint, inputs = _field(node, "type"), _field(node, "arguments")
        _require(children(node) == [hint, inputs] and node.child_count <= 8, _ALLOCATION)
        owner = self.hierarchy.declared(frame.owner, hint)
        _require(owner.node.type == "class_declaration" and "abstract" not in _modifiers(owner.node), _ALLOCATION)
        chain = self.hierarchy.lineage(owner)
        ancestors = tuple(self.metadata(c) for c in chain)
        fields = {k: v for info in ancestors for k, v in info.fields.items()}
        _limit(inputs.named_child_count <= 32, "constructor argument list limit exceeded")
        args = children(inputs)
        _limit(len(args) <= 16, "constructor argument limit exceeded")
        context = self.context(frame, node)
        actual = [self.expr(frame, arg, depth + 1) for arg in args]
        ref = Address(frame.file, node, frame.context)
        self.slots += len(fields)
        _require(ref not in self.heap, "repeated allocation site")
        _limit(len(self.heap) < 32 and self.slots <= 64, "object storage limit exceeded")
        self.allocations.setdefault(ref, (len(self.allocations), ancestors[0]))
        _limit(len(self.allocations) <= 96, "allocation evidence limit exceeded")
        self.charge(1 + len(fields))
        values = {k: _NULL if kind == "reference" else False if kind == "boolean_type" else _NUMBER
                  for k, (_, kind, _) in fields.items()}
        self.heap[ref] = ancestors[0], values
        self.construct(ancestors, ref, actual, frame, node, context, depth)
        return ref

    def construct(self, chain, ref, actual, caller, site, context, depth):
        info, *parents = chain
        ctor = info.constructor(len(actual))
        _visible(caller.owner, info.owner, ctor or info.owner.node)
        frame = _Frame(info.file, info.owner, None, ref, context, {})
        rows, local = [], {}
        if ctor:
            self.charge(ctor.descendant_count)
            _require(ctor.descendant_count <= 1536 and not ctor.has_error, _CTOR)
            self.link(caller.file, site, info.file, ctor)
            params = parameters(ctor, "java")
            _require(len(params) == len(actual), _CTOR)
            for p, arg in zip(params, actual, strict=True):
                key = _name(p)
                _require(key not in local, _CTOR)
                local[key] = _stored(_kind(p), arg)
            rows = children(_field(ctor, "body"))
        forwarded = []
        delegation = None
        if rows and rows[0].type == "explicit_constructor_invocation":
            delegation = rows.pop(0)
            target, args = _field(delegation, "constructor"), _field(delegation, "arguments")
            _require(target.type == "super" and children(delegation) == [target, args], _CTOR)
            _limit(args.named_child_count <= 32, "super argument list limit exceeded")
            for expr in children(args):
                key = _name(expr)
                _require(key in local, _CTOR)
                forwarded.append(local[key])
        if parents:
            self.construct(parents, ref, forwarded, frame, delegation or info.owner.node, context, depth)
        else:
            _require(not forwarded, _CTOR)
        # Default values exist for the whole allocation. Initialize only the
        # current declaring class, after its predecessor's normal completion.
        for key, (decl, kind, value) in info.fields.items():
            if value is not None:
                self.initialize(frame, ref, key, decl, kind, value, {}, depth)
        for row in rows:
            self.charge()
            items = children(row)
            _require(row.type == "expression_statement" and len(items) == 1
                     and items[0].type == "assignment_expression", _CTOR)
            tokens = parts(items[0])
            _require(len(tokens) == 3 and tokens[1].type == "=", _CTOR)
            to, _, value = tokens
            if to.type == "field_access":
                _require(_field(to, "object").type == "this", _CTOR)
                to = _field(to, "field")
            else:
                _require(_name(to) not in local, _CTOR)
            key = _name(to)
            _require(key in info.fields, _CTOR)
            decl, kind, _ = info.fields[key]
            self.initialize(frame, ref, key, decl, kind, value, local, depth)

    def initialize(self, frame, ref, key, decl, kind, expr, local, depth):
        if expr.type == "identifier":
            name = _name(expr)
            _require(name in local, _CTOR)
            value = local[name]
        else:
            _require(expr.type in {"object_creation_expression", "true", "false", "null_literal",
                                   "decimal_integer_literal", "string_literal"}, _CTOR)
            if expr.type == "object_creation_expression":
                _require(not children(_field(expr, "arguments")), _CTOR)
            value = self.expr(frame, expr, depth + 1)
        self.heap[ref][1][key] = _stored(kind, value)
        self.fields[frame.file, expr, frame.file, decl, True] = None
        _limit(len(self.fields) <= 128, "field evidence limit exceeded")


def describe(flow, file, node, unit, *, contract):
    result = dict(_base(node), dispatch="allocated", status="unsupported")
    if contract == "mixed":
        result.update(storage="indexed", accesses=[])
    try:
        _require(unit and unit.lang == "java" and isinstance(flow.resolver, TypedCalls),
                 "expected a Java object observation")
        if contract == "mixed":
            from .mixed_heap import MixedHeap
            analysis = MixedHeap(flow, _Cache())
        else:
            analysis = _Allocated(flow)
        report = analysis.describe(file, node, unit)
        report.update(status="solved", dispatch="allocated")
        report["assumptions"].append("exact local allocations, closed single class chain and plain direct interfaces")
        return report
    except (IndexLimit, _Capacity, SyntaxIndexExhausted, Exhausted, RecursionError) as exc:
        result.update(status="exhausted", reasons=[str(exc) or "allocation dispatch nesting limit exceeded"])
    except (Unsupported, Unresolved) as exc:
        result.update(reasons=[str(exc) or "unsupported Java allocation dispatch"])
    return result
