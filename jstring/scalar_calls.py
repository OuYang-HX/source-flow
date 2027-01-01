"""Call-site instantiation of small C++ scalar functions.

Each invocation gets private names and by-value slots. Reference parameters
point to caller storage from the start, including repeated actual arguments.
The only cross-frame state is borrowed slots and earlier escaping references.
"""
from __future__ import annotations

from .argument_sources import _at
from .decision_errors import Exhausted
from .direct_calls import IndexLimit, Unresolved
from .predicates import parts
from .scalar_aliases import _Binding, _State, _check, _inner, _items, _limit, _name, _scalar, _trace


class _Frame(_State):
    def __init__(self, query, chain):
        super().__init__(query.spend)
        self.query = query
        self.chain = chain
        self.past_selection = False

    def call(self, node, selected):
        # Preserve validation of the suffix without looking up any callees
        # that could only affect later reads.
        if selected or self.past_selection:
            self.past_selection = True
            return super().call(node, selected)
        q = self.query
        fields = parts(node)
        _check(len(fields) == 2 and _name(fields[0]) not in self.names, "expected a direct scalar call")
        args = _items(fields[1], "argument_list")
        self.spend(1 + len(args))
        if len(q.call_effects) >= q.limits.paths:
            raise Exhausted("scalar call count limit exceeded")
        event = dict(call=_at(q.file, node), depth=len(self.chain), arguments=len(args))
        q.call_effects.append(event)
        q.alias_sites += 1
        try:
            target = q.callers.resolver.resolve(q.file, node)
        except IndexLimit:
            raise
        except Unresolved:
            self.opaque(args, event, q.callers.resolver.prototype(q.file, fields[0], len(args)))
            return
        _check(target.file == q.file and target.unit not in self.chain and target.arguments == args,
               "recursive or nonlocal scalar helper")
        if len(q.active) - 1 + len(self.chain) > q.limits.depth:
            raise Exhausted("scalar call depth limit exceeded")
        q.owners.add((q.file, target.unit))
        if len(q.owners) > q.limits.functions:
            raise Exhausted("scalar call function limit exceeded")
        _limit(target.unit.descendant_count <= 4096)
        self.spend(1 + target.unit.descendant_count)
        name, params, body = self.header(target.unit)
        _check(name.text == fields[0].text and len(params) == len(args))
        child = _Frame(q, (*self.chain, target.unit))
        # Keep original slots even when their most recent value is unknown.
        # An unconditional store inside the helper can recover a definite source.
        borrowed = set(self.exposed)
        refs = []
        for index, (param, actual) in enumerate(zip(params, args, strict=True)):
            spec = parts(param)
            _check(param.type == "parameter_declaration" and len(spec) == 2)
            kind, formal = _scalar(spec[0]), spec[1]
            if formal.type == "identifier":
                child.bind(formal, _Binding(formal, kind))
                child.values[formal] = self.expr(actual)
            else:
                ref = parts(formal)
                _check(formal.type == "reference_declarator" and len(ref) == 2 and ref[0].text == b"&",
                       "unsupported scalar parameter")
                source = _inner(actual)
                binding = self.lookup(source)
                _check(binding.kind == kind, "reference type mismatch")
                child.bind(ref[1], _Binding(binding.slot, kind, (*binding.links, ref[1], source)))
                borrowed.add(binding.slot)
                refs.append(index)
        self.spend(1 + len(borrowed))
        child.exposed.update(self.exposed)
        child.values.update((slot, self.values[slot]) for slot in borrowed if slot in self.values)
        event.update(mode="body", target=_at(q.file, name), references=refs)
        q.alias_sites += 1
        child.statements(body, None, ())
        self.values.update((slot, child.values[slot]) for slot in borrowed if slot in child.values)
        self.exposed.update(child.exposed.intersection(borrowed))

    def opaque(self, args, event, prototype):
        # Only a parenthesized or bare scalar lvalue denotes existing storage.
        # expr rejects side effects, calls, pointers, casts and unknown operators
        # before any operand can be treated as a temporary.
        possible = []
        for index, arg in enumerate(args):
            self.expr(arg)
            inner = _inner(arg)
            if inner.type == "identifier" and (prototype is None or prototype[1][index][1]):
                self.exposed.add(self.lookup(inner).slot)
                possible.append(index)
        self.spend(len(self.exposed))
        for slot in self.exposed:
            self.values[slot] = None
        event.update(mode="opaque", possibleReferences=possible)
        if prototype is not None:
            event.update(mode="prototype", declaration=_at(self.query.file, prototype[0]))
            self.query.alias_sites += 1


def trace_calls(query, roots):
    return _trace(_Frame(query, (query.unit.node,)), query.unit, roots)
