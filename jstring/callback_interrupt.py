"""Can one complete callback run inside an unfinished interval of another?"""
from . import callback_overlap as paired
from .guarded_events import _check

COMMON = paired._COMMON[:2] + [
    "the second callback may run once to completion between consecutive events in the first",
    "channel masks are idempotent, initially empty and checked at the insertion gap",
    "keys only support equality, each callback input is stable throughout its invocation"]
NOTES = {
    "update": COMMON + ["latest read until the next write of the same key, a peer write intervenes"],
    "active": COMMON + ["balanced per-key non-reentrant intervals on both sides, a peer opens the same key"]
}


def _paths(registration):
    rows = {bit:part["events"] for part in registration["paths"] for bit in part["rows"]}
    _check(set(rows)=={0,1} and all(len(events)<=96 for events in rows.values()),
           "expected two finite input rows per callback")
    return rows


def _concrete(events,bit,nonzero):
    if not bit or not any(e["key"]==paired.VARIABLE for e in events):
        nonzero = (0,)
    for value in nonzero:
        yield [(e["role"],value if e["key"]==paired.VARIABLE else e["key"]) for e in events]


def _intervals(events,channel,active):
    # At each close, the start belongs to the most recent still active read.
    # A mask changed inside the interval can enable an otherwise hidden gap.
    pending,windows = {},[]
    enabled = True
    gaps = []
    for index,(role,key) in enumerate(events):
        if role in ("enter","leave"):
            if key==channel:
                enabled = role=="leave"
        elif role in ("read","open"):
            _check(not active or key not in pending,"repeated interval opening")
            pending[key] = index,len(gaps)
        elif key in pending:
            start,offset = pending.pop(key)
            if offset<len(gaps):
                windows.append((key,start,gaps[offset],index))
        else:
            _check(not active,"closing an inactive interval")
        if enabled:
            gaps.append(index)
    _check(not active or not pending,"unclosed active interval")
    return windows


def summarize(registrations,query):
    active = query=="active"
    left,right = map(_paths,registrations)
    channel = registrations[1]["channel"]
    # Equality and zero tests can only distinguish a printed key and a fresh
    # nonzero key. Two distinct fresh inputs cannot be required for a match.
    keys = {e["key"] for rows in (left,right) for events in rows.values() for e in events if e["key"]>0}
    keys.update(r["channel"] for r in registrations if r["channel"]>0)
    nonzero = sorted(keys) + [paired._KEYS]
    peers = [{},{}]
    target = "open" if active else "write"
    for bit,events in right.items():
        for trace in _concrete(events,bit,nonzero):
            if active:
                _intervals(trace,registrations[0]["channel"],True)
            for j,(role,key) in enumerate(trace):
                if role==target and (key not in peers[bit] or peers[bit][key]>j):
                    peers[bit][key] = j
    best = [None]*4
    for bit,events in left.items():
        for trace in _concrete(events,bit,nonzero):
            for key,i,gap,last in _intervals(trace,channel,active):
                for other,index in enumerate(peers):
                    if key in index:
                        row = bit*2 + other
                        candidate = i,index[key],gap,last
                        if best[row] is None or candidate<best[row]:
                            best[row] = candidate
    matching = [i for i,window in enumerate(best) if window is not None]
    return dict(inputs=4,matching=matching,comparison="present" if matching else "absent",
                witnesses=[list(w[:2]) if w else None for w in best],
                windows=[list(w[2:]) if w else None for w in best])
