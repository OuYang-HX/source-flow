"""Optional indexed heap for the Java object_paths question.

Entries contain exact allocation identities or null. Object, container and
element identities share a namespace. Storage belongs to a single Boolean
valuation and follows a receiver across local copies and direct calls.
"""
from __future__ import annotations

from .arguments import _at
from .decision_errors import Exhausted, Unsupported
from .direct_calls import IndexLimit, Unresolved, _require, arguments
from .domain import Address
from .indexed_types import Storage, declaration_type, declared, key, number
from .model import children
from .object_paths import (_Cache, _Capacity, _Class, _NULL, _Query, _VOID, _base, _field,
                           _limit, _name)
from .structure import SyntaxIndexExhausted
from .typed_calls import TypedCalls

_ACCESS = "expected a known indexed receiver and element type"
_RANGE = "indexed operation outside the declared extent"
_LIB = "unsupported collection operation"


class _Indexed(_Query):
    def __init__(self, flow, cache):
        super().__init__(flow, cache)
        self.accesses = {}

    def storage_type(self, file, hint, *, created=False):
        return declared(self.index, file, hint, created=created)

    def parameter_type(self, file, hint):
        if hint.type in {"generic_type", "array_type"}:
            if hint not in self.types:
                self.types[hint] = self.storage_type(file, hint)
            return self.types[hint]
        return super().parameter_type(file, hint)

    def signature(self, frame, node, depth=0):
        if node not in self.types and node.type == "identifier":
            decl = frame.binding(node)
            if decl:
                hint = declaration_type(decl)
                if hint.type in {"generic_type", "array_type"}:
                    self.types[node] = self.parameter_type(frame.file, hint)
        return super().signature(frame, node, depth)

    def member(self, frame, base, name, site, *, store=False):
        _require(base not in self.heap or isinstance(self.heap[base][0], _Class), _ACCESS)
        return super().member(frame, base, name, site, store=store)

    def allocate(self, frame, node, depth):
        hint = _field(node, "type")
        if hint.type != "generic_type":
            return super().allocate(frame, node, depth)
        args = _field(node, "arguments")
        _require(children(node) == [hint, args] and not children(args), _LIB)
        return self.new(frame, node, hint, depth)

    def reserve(self, amount):
        _limit(amount <= 64 and self.slots + amount <= 64, "indexed heap slot limit exceeded")
        self.slots += amount
        self.charge(1 + amount)

    def new(self, frame, node, hint, depth):
        self.context(frame, node)
        info = self.storage_type(frame.file, hint, created=True)
        self.check_element_type(info.element)
        self.types[node] = info
        ref = Address(frame.file, node, frame.context)
        _require(ref not in self.heap, "repeated indexed allocation")
        _limit(len(self.heap) < 32, "indexed allocation limit exceeded")
        self.allocations.setdefault(ref, (len(self.allocations), info))
        _limit(len(self.allocations) <= 96, "allocation evidence limit exceeded")
        values = {} if info.kind == "HashMap" else []
        self.heap[ref] = info, values
        if info.kind == "array":
            extent = _field(node, "dimensions")
            init = node.child_by_field_name("value")
            if init:
                _require(children(node) == [hint, extent, init] and extent.text == b"[]"
                         and init.type == "array_initializer", _ACCESS)
                items = children(init)
                self.reserve(len(items))
                for item in items:
                    values.append(self.element(frame, item, info, depth + 1))
                    self.note(frame, item, ref, "write")
            else:
                dims = children(extent)
                _require(children(node) == [hint, extent] and extent.type == "dimensions_expr"
                         and len(dims) == 1, _ACCESS)
                size = number(dims[0])
                self.reserve(size)
                values.extend([_NULL] * size)
        return ref

    def check_element_type(self, owner):
        self.metadata(owner)

    def element(self, frame, node, info, depth):
        value = self.expr(frame, node, depth)
        if value is not _NULL:
            _require(isinstance(value, Address) and value in self.heap
                     and isinstance(self.heap[value][0], _Class)
                     and self.heap[value][0].owner == info.element, _ACCESS)
        return value

    def note(self, frame, node, ref, role):
        allocation = self.allocations[ref][0]
        self.accesses[frame.file, node, allocation, role] = None
        _limit(len(self.accesses) <= 128, "indexed evidence limit exceeded")

    def array(self, frame, node, depth):
        ref = self.expr(frame, _field(node, "array"), depth + 1)
        _require(ref in self.heap, _ACCESS)
        info, items = self.heap[ref]
        _require(isinstance(info, Storage) and info.kind == "array", _ACCESS)
        offset = number(_field(node, "index"))
        _require(offset < len(items), _RANGE)
        return ref, info, items, offset

    def indexed_store(self, frame, site, value):
        ref, info, items, offset = self.array(frame, site, 0)
        items[offset] = self.element(frame, value, info, 1)
        self.note(frame, site, ref, "write")

    def expr(self, frame, node, depth=0):
        if node.type not in {"array_creation_expression", "array_access"}:
            return super().expr(frame, node, depth)
        self.charge()
        _limit(depth <= 24 and node.child_count <= 64, "object expression limit exceeded")
        if node.type == "array_creation_expression":
            return self.new(frame, node, _field(node, "type"), depth)
        ref, info, items, offset = self.array(frame, node, depth)
        self.note(frame, node, ref, "read")
        self.types[node] = "custom", info.element
        return items[offset]

    def invoke(self, frame, node, depth):
        base = node.child_by_field_name("object")
        if base and base.type == "identifier":
            decl = frame.binding(base)
            value = frame.values.get(decl)
            if value in self.heap and isinstance(self.heap[value][0], Storage):
                self.context(frame, node)
                info, entries = self.heap[value]
                _require(info.kind != "array" and info.compatible(self.signature(frame, base)), _ACCESS)
                _require(not node.child_by_field_name("type_arguments"), _LIB)
                name = _name(_field(node, "name"))
                args = arguments(node, "java")
                return self.operation(frame, node, depth, value, info, entries, name, args)
        # A library receiver from an arbitrary expression has no modeled
        # dispatch. The ordinary path checks declarations before invocation.
        return super().invoke(frame, node, depth)

    def operation(self, frame, node, depth, ref, info, entries, name, args):
        mapping = info.kind == "HashMap"
        if not mapping and name == "add" and len(args) == 1:
            value = self.element(frame, args[0], info, depth + 1)
            self.reserve(1)
            entries.append(value)
            self.note(frame, node, ref, "append")
            return True
        _require((name == "get" and len(args) == 1) or len(args) == 2
                 and name == ("put" if mapping else "set"), _LIB)
        index = key(args[0]) if mapping else number(args[0])
        # Evaluate the value expression before obtaining the old entry.
        # It may itself write to this same storage through another alias.
        update = self.element(frame, args[1], info, depth + 1) if len(args) == 2 else _VOID
        if mapping:
            prior = entries.get(index, _NULL)
        else:
            _require(index < len(entries), _RANGE)
            prior = entries[index]
        self.types[node] = "custom", info.element
        if update is _VOID:
            self.note(frame, node, ref, "read")
        else:
            if mapping and index not in entries:
                self.reserve(1)
            entries[index] = update
            self.note(frame, node, ref, "replace")
        return prior

    def allocation(self, ref, i, info):
        if not isinstance(info, Storage):
            return super().allocation(ref, i, info)
        return dict(_at(ref.file, ref.site), id=i, storage=info.kind,
                    typeSite=_at(ref.file, _field(ref.site, "type")),
                    context=[_at(self.sites[site], site) for site in ref.context])

    def describe(self, file, node, unit):
        data = super().describe(file, node, unit)
        data.update(status="solved", storage="indexed", accesses=[
            dict(site=_at(f, n), allocation=i, role=r) for f, n, i, r in self.accesses])
        data["assumptions"].append("fresh reference arrays and exact standard Java collections, no external mutation")
        return data


def describe(flow, file, node, unit, *, contract):
    result = dict(_base(node), storage="indexed", status="unsupported", accesses=[])
    try:
        _require(unit and unit.lang == "java" and isinstance(flow.resolver, TypedCalls),
                 "expected a Java object observation")
        return _Indexed(flow, _Cache()).describe(file, node, unit)
    except (IndexLimit, _Capacity, SyntaxIndexExhausted, Exhausted, RecursionError) as exc:
        result.update(status="exhausted", reasons=[str(exc) or "indexed analysis nesting limit exceeded"])
    except (Unsupported, Unresolved) as exc:
        result.update(reasons=[str(exc) or "unsupported Java storage"])
    return result
