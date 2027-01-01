"""Interleavings of two finite paths. One bit per next event of the peer."""
from . import callback_overlap as paired

_BOTH = paired._COMMON[:2]+[
    "one invocation each after setup, serial steps in either order, no other actors",
    "balanced non-reentrant constant locks initially free, only acquisition can block"]
NOTES = {"access": _BOTH+["reachable simultaneous next accesses on one key with at least one write"],
         "blocked": _BOTH+["reachable next acquisitions both waiting on the other invocation"]}


def _extend(seeds,allowed):
    """Fill each run of allowed positions to the right of its first seed."""
    reach = seeds & allowed
    distance = 1
    while allowed and reach:
        step = reach | ((reach<<distance)&allowed)
        if step==reach:
            break
        reach = step
        allowed &= allowed<<distance
        distance *= 2
    return reach


class _Right:
    def __init__(self,events,access):
        self.columns = (1<<len(events))-1
        self.held,self.takes = {},{}
        started = {}
        reads = []
        for j,role,key,_ in events:
            if role=="enter":
                started[key] = 1<<(j+1)
                self.takes[key] = self.takes.get(key,0)|(1<<j)
            elif role=="leave":
                # Held strictly after entering, up to and including the release.
                span = (1<<(j+1))-started.pop(key)
                self.held[key] = self.held.get(key,0)|span
            elif access:
                reads.append((j,role,key,None))
        self.reads = paired._index(reads,False) if access else None

    def first(self,events):
        # Moving down or right advances exactly one actor. Local pairing has
        # already been checked, so a move is enabled iff the new held sets
        # are disjoint. Neither query can match after either path finishes.
        reach = 1
        for i,role,key,held in events:
            allowed = self.columns
            for lock in held:
                allowed &= ~self.held.get(lock,0)
            reach = _extend(reach,allowed)
            if not reach:
                return None
            if self.reads is not None:
                if role not in ("read","write"):
                    continue
                hits = reach & paired.candidates(role,key,self.reads)
            else:
                if role!="enter" or not reach & self.held.get(key,0):
                    continue
                waits = 0
                for lock in held:
                    waits |= self.takes.get(lock,0)
                hits = reach & self.held[key] & waits
            if hits:
                return [i,(hits & -hits).bit_length()-1]
        return None


def summarize(registrations,query):
    def expand(item):
        return {bit:tuple(paired.accesses(part,bit,True,all_steps=True))
                for part in item["paths"] for bit in part["rows"]}

    a,b = map(expand,registrations)
    indexed = {events:_Right(events,query=="access") for events in set(b.values())}
    pairs = {(x,y):indexed[y].first(x) for x in set(a.values()) for y in indexed}
    witnesses = [pairs[a[i>>1],b[i&1]] for i in range(4)]
    matches = [i for i,pair in enumerate(witnesses) if pair is not None]
    return dict(inputs=4,matching=matches,witnesses=witnesses,comparison="present" if matches else "absent")
