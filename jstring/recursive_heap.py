"""Bounded Java recurrence by rooted isomorphism on active method entries."""
from .arguments import _at
from .completion_heap import Completion
from .direct_calls import _require
from .java_heap_steps import local
from .object_paths import _NULL, _REFS, _limit

NOTE = ("deterministic calls, single entry receiver, no reflection, stack inspection or resource limits; "
        "cycle means another descent with the same observable state on an active call")


class _Recurrence(Exception):
    """A non-returning descent is neither a Java throw nor an ordinary return."""


def _opaque(value):
    return value is not _NULL and type(value) not in (bool,int) and not isinstance(value,_REFS)


def _shape(query,receiver,actuals):
    """Number reachable addresses on first encounter from a common ordered set of roots."""
    seen,refs,heap = {},[],[]
    def value(v):
        query.charge()
        if isinstance(v,_REFS):
            _require(v in query.heap,"unresolved recursive heap reference")
            if v not in seen:
                seen[v] = len(refs)
                refs.append(v)
            return "ref",seen[v]
        if v is _NULL:
            return "null",
        if v is None:
            return "absent",
        if type(v) in (bool,int):
            return type(v),v
        # Comparing this marker never proves equality of the concrete
        # contents. Reading any such slot invalidates earlier candidates.
        return "unobserved",

    def fields(slots):
        return tuple((key,value(slots[key])) for key in sorted(slots))

    roots = value(receiver),tuple(map(value,actuals))
    shared = tuple((owner.node,fields(query.shared[owner]))
                   for owner in sorted(query.shared,key=lambda owner:owner.qualified_name))
    for ref in refs:
        info,slots = query.heap[ref]
        link = value(query.outers[ref]) if ref in query.outers else ()
        heap.append((info.owner.node,link,fields(slots)))
    return roots,shared,tuple(heap)


class Cycles(Completion):
    def __init__(self,flow):
        super().__init__(flow)
        self.cycles = []

    def member(self,frame,base,name,site,*,store=False):
        values,key,kind = super().member(frame,base,name,site,store=store)
        if not store and _opaque(values.get(key)):
            self.epoch += 1
        return values,key,kind

    def run(self,file,method,actuals,receiver,context,*,selected=None):
        if selected is not None:
            self.chain,self.entries,self.epoch = [],{},0
            try:
                return super().run(file,method,actuals,receiver,context,selected=selected)
            except _Recurrence as cycle:
                self.cycles.append(dict(mask=self.mask,**cycle.args[0]))
                self.outcomes.append(dict(mask=self.mask,outcome="cycle"))
                return None

        # The call site has already been resolved, its arguments evaluated,
        # and (for a constructor) its instance initializers applied.
        params = self.method(file,method)[2]
        _require(len(params)==len(actuals) and context,"invalid recursion frame")
        slots = [local(p,v) for p,v in zip(params,actuals,strict=True)]
        key = None
        call = context[-1]
        frame = dict(call=_at(self.sites[call],call),declaration=_at(file,method))
        if not any(map(_opaque,slots)):
            image = _shape(self,receiver,slots)
            key = file,method,self.epoch,image
            if key in self.entries:
                start = self.entries[key]
                route = self.chain[start:]+[frame]
                _limit(len(route)<=12,"recursive route limit exceeded")
                raise _Recurrence(dict(frames=route,reachableObjects=len(image[2]),
                                       sharedSlots=sum(len(fields) for _,fields in image[1])))
            self.entries[key] = len(self.chain)
        self.chain.append(frame)
        try:
            return super().run(file,method,actuals,receiver,context)
        finally:
            self.chain.pop()
            if key is not None:
                del self.entries[key]
