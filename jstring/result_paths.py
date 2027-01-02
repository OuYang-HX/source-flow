"""First explicit check of a selected scalar result, with path-local copies."""
from .decision_errors import Exhausted
from .range_program import need

MAX_EVENTS, MAX_STATES, MAX_SITES = 512,4096,64


def limit(test):
    if not test:
        raise Exhausted("result path budget exceeded")


def _slot(slot,total):
    need(type(slot) is int and 0<=slot<total,"unbound result slot")
    return 1<<slot


def solve(program,total,*,transfer=False):
    """The graph is populated on demand or replayed from position-only evidence.

    Keep separate alias sets at a merge. A union would certify a later test
    even on paths on which the tested binding was already overwritten.
    """
    need(type(total) is int and 0<=total<=128,"invalid result slot count")
    checked,escaped,copies = set(),set(),set()
    visited,active,continued = set(),set(),set()
    # One deterministic counterexample route for a reviewer. Other terminal
    # sites remain in the full report even when their prefixes are shared.
    route,example,forwarded = [],[],[]
    def forward():
        need(transfer,"result forwarded to the caller")
        if not forwarded:
            forwarded.extend(route)
    def escape(i,reason):
        escaped.add((i,reason))
        if not example:
            example.extend(route)

    stack = [(0,0,False)]
    while stack:
        pc,mask,pop = stack.pop()
        state = pc,mask
        if pop:
            route.pop()
            active.remove(state)
            visited.add(state)
            continue
        if state in visited:
            continue
        need(state not in active,"unresolved cycle before checking the result")
        limit(len(visited)+len(active)<MAX_STATES)
        route.append(pc)
        active.add(state)
        stack.append((pc,mask,True))
        row = program.read(pc)
        kind = row["kind"]
        if pc==0:
            need(mask==0 and kind in ("start","inline","discard","forward"),"invalid result start")
            if kind=="forward":
                forward()
                continue
            if kind=="inline":
                checked.add(pc)
                continue
            if kind=="discard":
                escape(pc,"discard")
                continue
            mask = _slot(row["slot"],total)
        elif kind=="write":
            target = _slot(row["slot"],total)
            if "fromSlot" in row and mask & _slot(row["fromSlot"],total):
                copies.add(pc)
                mask |= target
            else:
                mask &= ~target
                if not mask:
                    escape(pc,"overwrite")
                    continue
        elif kind=="compare":
            if mask & _slot(row["fromSlot"],total):
                checked.add(pc)
                continue
        elif kind in ("exit","return"):
            if "fromSlot" in row and mask & _slot(row["fromSlot"],total):
                forward()
                continue
            escape(pc,kind)
            continue
        else:
            need(kind in ("pass","branch"),"invalid result operation")
        continued.add(pc)
        targets = program.follow(pc)
        expected = 2 if kind in ("compare","branch") else 1
        need(type(targets) is list and len(targets)==expected
             and all(type(i) is int and 0<i<MAX_EVENTS for i in targets),"incomplete result control flow")
        stack.extend((i,mask,False) for i in reversed(targets))
    limit(len(checked)+len(escaped)+len(copies)<=MAX_SITES)
    need(checked or escaped or forwarded,"no result path evidence")
    events = program.events
    need({p for p,_ in visited}==set(range(len(events)))
         and all(("next" in e)==(i in continued) for i,e in enumerate(events)),"disconnected result evidence")
    extra = dict(forwardPath=forwarded) if transfer else {}
    return dict(**extra,comparison="present" if escaped else "absent",states=len(visited),uncheckedPath=example,
                checks=[events[i]["at"] for i in sorted(checked)],
                uncheckedExits=[dict(events[i]["at"],kind=reason) for i,reason in sorted(escaped)],
                copies=[events[i]["at"] for i in sorted(copies)])


class Replay:
    def __init__(self,events,path):
        from .review_observations import _point
        need(type(events) is list and 1<=len(events)<=MAX_EVENTS)
        for e in events:
            need(type(e) is dict and type(e.get("kind")) is str and _point(e["at"],path))
            expected = {"kind","at"}
            if e["kind"] in ("start","write"):
                expected.add("slot")
            if e["kind"]=="compare" or (e["kind"] in ("return","write") and "fromSlot" in e):
                expected.add("fromSlot")
            need(e.keys()-{"next"}==expected)
        self.events = events

    def read(self,pc):
        return self.events[pc]

    def follow(self,pc):
        return self.events[pc]["next"]
