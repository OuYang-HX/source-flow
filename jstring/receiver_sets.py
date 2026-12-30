"""Bounded may-points-to facts for an opt-in Java integral query.

A receiver's allocation set is carried by the abstract value through the
worklist. Evidence is for explanation only. It never supplies missing sites.
Only a single receiver still owns a heap cell for a strong field update.
"""
from __future__ import annotations

from .direct_calls import IndexLimit, Target, Unresolved, _CACHE_LIMIT, _require, _scope, arguments
from .domain import AllocationSet, MAX_RECEIVERS, Step, join, literal
from .inferred_constraints import _JAVA, _unwrap
from .predicates import declared
from .receiver_calls import ReceiverCalls, ReceiverFlow, _Observer, _Site
from .receiver_types import Classes, simple
from .symbols import Owner, _modifiers
from .typed_calls import TypedCalls


class _DeclaredSite(_Site):
    """Use the type of the *read* for overloads, never the type of a new expression."""

    def _local(self, node):
        simple(node)
        name = self.locals.declaration(node)
        _require(name and name != node and name.end_byte <= node.start_byte, "not a local receiver")
        slot = name.parent
        formal = slot.type == "formal_parameter"
        _require((formal or slot.type == "variable_declarator" and
                  slot.parent.type == "local_variable_declaration") and
                 not slot.child_by_field_name("dimensions"), "unsupported receiver binding")
        hint = (slot if formal else slot.parent).child_by_field_name("type")
        _require(hint and hint.type in {"type_identifier", "scoped_type_identifier"},
                 "expected an explicit receiver type")
        self.proof.update({Step(self.file, name, "receiver declaration"),
                           Step(self.file, hint, "receiver type")})
        return self.types.declared(self.owner, hint)

    def check(self, method):
        # Do not dispatch while choosing the compile-time signature.
        # Classes.dispatch will check access and the body for *every* site.
        return method


class JoinedCalls(ReceiverCalls):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # The declaration's primitive result type is stable across partitions.
        # The set of implementations is not. Never memoize it by call node.
        self.result_types = {}

    def _declared(self, file, node):
        base = node.child_by_field_name("object")
        _require(base and base.end_byte-base.start_byte <= 512 and _unwrap(base).type == "identifier",
                 "expected a simple local receiver")
        scope = _scope(node, self.ev.root_of(file), "java")
        actual = arguments(node, "java")
        name = simple(node.child_by_field_name("name"))
        index = self._index("java")
        owner = index.owner(file, node)
        _require(isinstance(owner, Owner) and owner._member == scope, "unknown receiver owner")
        if self.classes is None:
            self.classes = Classes(index)
        site = _DeclaredSite(self, file, index, owner, base)
        _require(site.value and site.locals.declaration(_unwrap(base)), "expected a local receiver")
        # An isolated overload search cannot install path-dependent successes or
        # nested dispatch heights into the ordinary single-target cache.
        proof = self._linear_steps()
        proof._groups, proof._locations = self._groups, self._locations
        proof._signatures, proof._type_cache = self._signatures, self._type_cache
        method = TypedCalls._java_method(proof, file, node, index, owner, base, name, qualified=site)
        _require(not isinstance(method, str), "unconfirmed method")
        token = declared(method, "java", result=True, storage=True)
        _require(token in _JAVA, "expected an integer method")
        declaring = method.parent.parent
        _require(declaring.type == "class_declaration", "unsupported declaring type")
        base_owner = Owner(index._paths[declaring], declaring)
        if denied := index._access(owner, base_owner, _modifiers(method)):
            raise Unresolved(denied)
        source = self._locations[declaring.parent]
        site.proof.add(Step(source, method, "compile-time method"))
        pair = _JAVA[token], Step(source, method.child_by_field_name("type"), "return type")
        if len(self.result_types) < _CACHE_LIMIT:
            self.result_types[file, node] = pair
        return site, method, actual, pair

    def receiver_type(self, file, node):
        # This is a signature fact. It does not imply an executable target,
        # non-nullness or any particular value on the path under inspection.
        known = self.result_types.get((file, node))
        if known is not None:
            return known
        try:
            return self._declared(file, node)[3]
        except Unresolved:
            return None

    def targets(self, flow, node, value):
        file = flow.file
        site, method, actual, result = self._declared(file, node)
        owner = site.owner
        _require(owner._member == flow.ir.node, "receiver crosses method boundary")
        token = result[0].name
        targets = {}
        for address in sorted(value.sites, key=lambda a: (a.file, a.site.start_byte, a.site.end_byte)):
            created = address.site
            _require(address.file == file and address.context == flow.context and
                     _scope(created, self.ev.root_of(file), "java") == flow.ir.node,
                     "nonlocal receiver allocation")
            runtime = self.classes.created(owner, created)
            chain = self.classes.chain(runtime)
            _require(site.target in chain, "incompatible runtime receiver")
            selected = self.classes.dispatch(owner, site.target, runtime, method, value=True, null=False)
            self.classes.check_body(selected)
            _require(declared(selected, "java", result=True, storage=True) == token,
                     "conflicting override return types")
            location = self._locations[selected.parent.parent.parent]
            params = self._signature(location, selected)
            _require(len(params) == len(actual), "unexpected actual arguments")
            site.proof.add(Step(file, created, "receiver allocation"))
            targets[selected] = Target(location, selected, params, actual)
        return tuple(targets.values()), site.proof


class _JoinedObserver(_Observer):
    def allocate(self, node):
        value = super().allocate(node)
        if node.type == "object_creation_expression" and value.ref is not None:
            return AllocationSet("reference", nullness="non-null", ref=value.ref, steps=value.steps,
                                 sites=frozenset({value.ref}))
        return value

    def _compatible_arm(self, expr, kind):
        # A declared local supplies the receiver's static type. A known branch
        # is sufficient for its allocation, even if the other class differs.
        if kind == "reference" and _unwrap(expr).type in {"object_creation_expression", "identifier",
                                                          "ternary_expression", "null_literal"}:
            return True
        return super()._compatible_arm(expr, kind)

    def _binary_result(self, left, op, right, a, b, width):
        if op in {"==", "!="} and isinstance(a, AllocationSet) and isinstance(b, AllocationSet):
            if a.sites.isdisjoint(b.sites):
                return literal(op == "!=").via(a.steps, b.steps)
            if a.ref is not None and a.ref == b.ref:
                return literal(op == "==").via(a.steps, b.steps)
        return super()._binary_result(left, op, right, a, b, width)

    def unresolved(self, node, args, receiver):
        if (not isinstance(receiver, AllocationSet) or not 1 <= len(receiver.sites) <= MAX_RECEIVERS
                or receiver.nullness != "non-null" or len(self.flow.stack) >= 8):
            return super().unresolved(node, args, receiver)
        flow = self.flow
        flow.budget.spend(16 + len(receiver.steps) + 8*len(receiver.sites))
        try:
            _require(sum(s.role == "definition" for s in receiver.steps) < 16,
                     "receiver alias limit exceeded")
            choices, proof = flow.owner.resolver.targets(flow, node, receiver)
            result = None
            for i, target in enumerate(choices):
                if i:
                    flow.budget.expand()  # The ordinary invoke already charged the first.
                _require(target.unit not in flow.stack, "recursive receiver dispatch")
                value = flow.owner.immediate(flow, self, node, target, args)
                _require(value is not None and value.kind == "integer", "expected a simple integer return")
                result = value if result is None else join(result, value)
            _require(result is not None, "no proven receiver targets")
            flow.budget.spend(len(proof))
            return result.via(receiver.steps, proof)
        except IndexLimit:
            return self.opaque(node, "call-index-limit")
        except Unresolved:
            return super().unresolved(node, args, receiver)


class JoinedFlow(ReceiverFlow):
    interpreter = _JoinedObserver
