"""Preserve branch-local allocation identities through a plain parameter return.

There is no interprocedural heap. Cache the slot selected by the signature,
never its value in a particular predecessor frame. A call with an opaque
result contributes unknown, even when another call to the same helper worked.
"""
from .callers import _span
from .direct_calls import IndexLimit, Unresolved
from .identities import Identities, _Stop
from .object_syntax import unwrap
from .parameter_return import project
from .structure import position

_CALLS = frozenset({"call", "call_expression", "method_invocation"})
_MAX_CALLS = 64
_MAX_NODES = 16384


class _Projection(Identities):
    def __init__(self, flow, file, unit):
        super().__init__(unit)
        self.flow, self.file = flow, file
        self.remaining = _MAX_NODES
        self.slots = {}
        self.links, self.boundaries = [], []

    def _lookup(self, call):
        if len(self.slots) >= _MAX_CALLS:
            raise _Stop("parameter return call limit exceeded")
        try:
            target = self.flow.resolver.resolve(self.file, call)
            self.remaining -= target.unit.descendant_count + call.descendant_count
            if self.remaining < 0:
                raise _Stop("parameter return work limit exceeded")
            lang = self.flow.ev.language_of(target.file)
            index = project(target, lang)
            # Restrict all arguments to ordinary, known local bindings. No
            # copying implicit boxing, external reads or hidden rebinding.
            slots = []
            for actual in target.arguments:
                decl = self.ir.bindings.declaration(actual)
                if decl not in self.ir.slots or decl in self.primitive:
                    raise Unresolved("expected local reference arguments")
                slots.append(self.ir.slots[decl])
        except IndexLimit as exc:
            raise _Stop(str(exc)) from exc
        except Unresolved as exc:
            self.boundaries.append(dict(file=self.file, reason=str(exc), **position(call)))
            return None
        self.links.append(dict(kind="parameter-argument", callerFile=self.file, calleeFile=target.file,
                               callByteOffset=_span(call), calleeByteOffset=_span(target.unit),
                               parameterIndex=index, parameterByteOffset=_span(target.params[index]),
                               argumentByteOffset=_span(target.arguments[index])))
        return slots[index]

    def _assign(self, expr, frame, allocations, depth=0):
        if expr is not None and depth < 8 and expr.child_count <= 64:
            atom = unwrap(expr)
            if atom.type in _CALLS:
                if atom not in self.slots:
                    self.slots[atom] = self._lookup(atom)
                i = self.slots[atom]
                return (None if i is None else frame[i],)
            # Leave wrappers intact for the original traversal depth cap.
        return super()._assign(expr, frame, allocations, depth)

    def _result(self, node, block):
        result = super()._result(node, block)
        return dict(result, returnLinks=self.links, boundaries=self.boundaries,
                    assumptions=["direct calls in the supplied snapshot",
                                 "ordinary completion and stable declaration bindings",
                                 "allocation identity only, no heap contents"])


def describe(flow, file, node, unit, *, contract):
    # A query-local graph never retains the Inspector or the resolver. One
    # detached entry per caller, separate from ordinary identities answers.
    saved = getattr(unit, "_parameter_result", None)
    if saved is not None and saved[0] == file and saved[1] == node:
        return saved[2]
    result = _Projection(flow, file, unit).describe(node)
    unit._parameter_result = (file, node, result)
    return result
