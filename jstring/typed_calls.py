"""Opt-in Java overload and closed instance dispatch on the direct-call index."""
from __future__ import annotations

from .direct_calls import DirectCalls, Unresolved, _CACHE_LIMIT, _require, arguments
from .model import children, text
from .structure import enclosing
from .symbols import Owner
from .type_facts import TypeCache, TypeFacts, _Inference


class _DispatchLimit(Exception):
    """Do not memoize a nested failure caused by a parent query's budget."""


NESTING_LIMIT = "type dispatch nesting limit exceeded"


class TypedCalls(DirectCalls):
    """Keep ordinary direct lookups cheap. Require proof on every new path."""

    require_applicability = False
    _java_receivers = DirectCalls._java_receivers | {"object_creation_expression"}

    def __init__(self, evaluator, *, max_nodes: int = 200_000, unit_for=None):
        super().__init__(evaluator, max_nodes=max_nodes, unit_for=unit_for)
        self._type_cache = None
        self._levels = []
        self._searches = 0
        self._heights = {}

    @property
    def types(self):
        # The type view needs a live resolver. Only retain its passive indexes
        # here so dropping a snapshot releases all of its trees immediately.
        if self._type_cache is None:
            self._type_cache = TypeCache()
        return TypeFacts(self.ev, self, unit_for=self._unit_for, _cache=self._type_cache)

    def _reserve(self, depth, searches):
        # Every proof has a type depth. Only a receiver search or an
        # overload set also consumes the smaller dispatch budget.
        if len(self._levels) + depth > _Inference.max_depth or self._searches + searches > 12:
            raise _DispatchLimit()

    def _include(self, depth, searches):
        add, previous_depth, previous_searches = self._levels[-1]
        self._levels[-1] = add, max(previous_depth, depth + 1), max(previous_searches, searches + add)

    def resolve(self, file, node):
        if self._levels:
            # Reuse of an inner call must not turn an over-deep derivation
            # into a valid outer one. Ordinary direct targets have height 0.
            key = file, node
            if key in self._results and (height := self._heights.get(key)):
                self._reserve(*height)
                self._include(*height)
        return super().resolve(file, node)

    def _java_method(self, file, node, index, owner, receiver, name, *, qualified=None):
        qualifier = text(receiver) if receiver else None
        if qualified is None:
            group = index.method_group(owner, None if qualifier == "this" else qualifier, name)
        else:
            # A separately checked type or expression name. Keep the normal
            # overload, access, depth and dynamic-dispatch checks below.
            group = qualified.group(name)
        instance = isinstance(group, str)
        if not instance:
            target, choices = group
            if qualified is None and len(choices) == 1 and not self.require_applicability:
                return index.check_direct(owner, qualifier, target, choices[0])
        elif not receiver or receiver.type not in {"identifier", "object_creation_expression"}:
            raise Unresolved(group)
        cost = int(instance or len(choices) != 1 or bool(qualified and qualified.value))
        self._reserve(1, cost)
        self._levels.append((cost, 1, cost))
        self._searches += cost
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
            if qualified is not None:
                selected = qualified.check(method)
            else:
                selected = index.check_direct(owner, qualifier, target, method, instance=instance)
            if not isinstance(selected, str) and len(self._results) < _CACHE_LIMIT:
                self._heights[file, node] = self._levels[-1][1:]
            return selected
        except _DispatchLimit:
            if len(self._levels) == 1:
                raise Unresolved(NESTING_LIMIT) from None
            raise
        finally:
            cost, depth, searches = self._levels.pop()
            self._searches -= cost
            if self._levels:
                self._include(depth, searches)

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
