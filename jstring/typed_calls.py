"""Opt-in Java overload and closed instance dispatch on the direct-call index."""
from __future__ import annotations

from .direct_calls import DirectCalls, Unresolved, _CACHE_LIMIT, _require, arguments
from .model import children, text
from .structure import enclosing
from .symbols import Owner, _modifiers
from .type_facts import TypeCache, TypeFacts, _Inference


class _DispatchLimit(Exception):
    """Do not memoize a nested failure caused by a parent query's budget."""


class TypedCalls(DirectCalls):
    """Keep ordinary direct lookups cheap. Require proof on every new path."""

    _java_receivers = DirectCalls._java_receivers | {"object_creation_expression"}

    def __init__(self, evaluator, *, max_nodes: int = 200_000, unit_for=None):
        super().__init__(evaluator, max_nodes=max_nodes, unit_for=unit_for)
        self._type_cache = None
        self._levels = []
        self._heights = {}

    @property
    def types(self):
        # The type view needs a live resolver. Only retain its passive indexes
        # here so dropping a snapshot releases all of its trees immediately.
        if self._type_cache is None:
            self._type_cache = TypeCache()
        return TypeFacts(self.ev, self, unit_for=self._unit_for, _cache=self._type_cache)

    def resolve(self, file, node):
        if self._levels:
            # Reuse of an inner call must not turn an over-deep derivation
            # into a valid outer one. Ordinary direct targets have height 0.
            key = file, node
            if key in self._results and (height := self._heights.get(key, 0)):
                if len(self._levels) + height > 12:
                    raise _DispatchLimit()
                self._levels[-1] = max(self._levels[-1], height + 1)
        return super().resolve(file, node)

    def _java_method(self, file, node, index, owner, receiver, name):
        qualifier = text(receiver) if receiver else None
        group = index.method_group(owner, None if qualifier == "this" else qualifier, name)
        instance = isinstance(group, str)
        if not instance:
            target, choices = group
            if len(choices) == 1:
                return index.check_direct(owner, qualifier, target, choices[0])
        elif not receiver or receiver.type not in {"identifier", "object_creation_expression"}:
            raise Unresolved(group)
        if len(self._levels) >= 12:
            raise _DispatchLimit()
        self._levels.append(1)
        try:
            types = self.types
            types._java_index()
            query = _Inference(types)
            if instance:
                _require(receiver.type != "identifier" or index.unambiguous_local_receiver(owner, qualifier),
                         "shadowed or ambiguous receiver")
                self._check_receiver(receiver)
                target = query.expr(file, receiver).identity
                _require(isinstance(target, Owner), "unresolved instance type")
                group = index.method_group(owner, None, name, receiver=target)
                if isinstance(group, str):
                    raise Unresolved(group)
                target, choices = group
            source = self._locations[target.node.parent]
            method = self._select(file, node, query, source, choices)
            if owner.node != target.node:
                modifiers = _modifiers(method)
                same_package = owner.qualified_name.rpartition(".")[0] == target.qualified_name.rpartition(".")[0]
                _require("private" not in modifiers and
                         (same_package or "public" in modifiers and "public" in _modifiers(target.node)),
                         "inaccessible Java method")
            selected = index.check_direct(owner, qualifier, target, method, instance=instance)
            if not isinstance(selected, str) and len(self._results) < _CACHE_LIMIT:
                self._heights[file, node] = self._levels[-1]
            return selected
        except _DispatchLimit:
            if len(self._levels) == 1:
                raise Unresolved("type dispatch nesting limit exceeded") from None
            raise
        finally:
            height = self._levels.pop()
            if self._levels:
                self._levels[-1] = max(self._levels[-1], height + 1)

    def _check_receiver(self, receiver):
        if receiver.type == "object_creation_expression":
            _require(not children(receiver.child_by_field_name("arguments")), "unsupported constructor arguments")
            return
        bindings = self.types._locals(enclosing(receiver), "java")
        for _ in range(16):
            if bindings.unchanged_parameter(receiver):
                return
            initial = bindings.initializer(receiver)
            _require(initial and initial.end_byte <= receiver.start_byte
                     and initial.type in {"identifier", "method_invocation", "object_creation_expression"},
                     "unknown or unstable receiver")
            if initial.type != "identifier":
                return
            receiver = initial
        raise Unresolved("receiver alias limit exceeded")

    def _select(self, file, node, query, source, choices):
        _require(0 < len(choices) <= 32, "unresolved or excessive Java overloads")
        actual = arguments(node, "java")
        # Check every signature first. In particular a variadic or generic
        # alternative cannot safely be discarded using its written arity.
        candidates = [(method, self._signature(source, method)) for method in choices]
        candidates = [(method, params) for method, params in candidates if len(params) == len(actual)]
        _require(candidates, "argument count mismatch")
        keys = tuple(query.expr(file, n).key for n in actual)
        matches = []
        for method, params in candidates:
            types = []
            for param in params:
                declaration = param.parent
                _require(not declaration.child_by_field_name("dimensions"), "unsupported array parameter")
                types.append(query.declared(source, declaration.child_by_field_name("type")).key)
            if tuple(types) == keys:
                matches.append(method)
        _require(len(matches) == 1, "expected a unique exact Java signature")
        return matches[0]
