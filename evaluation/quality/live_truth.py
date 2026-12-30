"""Independent finite reachability test and direct-only stress fixtures."""
from __future__ import annotations

from collections import defaultdict

from .live_fixtures import require

INCOMPLETE = "requires complete local bindings and control flow"
SIZE = "liveness size limit exceeded"
LOCATION = "liveness location limit exceeded"
ITERATIONS = "liveness iteration limit exceeded"
OUTSIDE = "local access outside modeled blocks"


def rejection(s, g, why):
    notes = []
    for note in s["reasons"] + g["reasons"]:
        if note not in notes:
            notes.append(note)
    return dict(complete=False,reasons=notes+[why],variables=[],blocks=[])


def truth(symbols, graph):
    """Enumerate paths from each block until a use or a killing definition.

    For complete, in-budget graphs only. The first read in a read/write
    block precedes its kill in this statement-level abstraction. A path
    avoiding both may cycle, so expand each block at most once per query.
    """
    require(symbols["complete"] and graph["complete"], "needs complete graph")
    nodes, declarations = graph["blocks"],symbols["symbols"]
    variables, uses, defs = [],defaultdict(set),defaultdict(set)
    for i, declaration in enumerate(declarations):
        variables.append({"id":i, "name":declaration["name"],"declaration":declaration["declaration"]})
        for side, result in (("reads",uses),("writes",defs)):
            for access in declaration[side]:
                x,y = (access["byteOffset"][key] for key in ("start","end"))
                owners = []
                for block in nodes:
                    a,b = (block["byteOffset"][key] for key in ("start","end"))
                    if a < b and a <= x and y <= b:
                        owners.append((b-a,a,block["id"]))
                require(owners, "missing owner in truth input")
                result[min(owners)[-1]].add(i)

    arcs = defaultdict(list)
    for edge in graph["edges"]:
        arcs[edge["from"]].append(edge["to"])

    def can_read(start, variable):
        pending = [start]
        seen = set()
        while pending:
            current = pending.pop()
            if current in seen:
                continue
            if variable in uses[current]:
                return True
            if variable not in defs[current]:
                pending.extend(arcs[current])
            seen.add(current)
        return False

    before = {b["id"]:[i for i in range(len(declarations)) if can_read(b["id"],i)] for b in nodes}
    result = []
    for node in nodes:
        k = node["id"]
        after = sorted({i for tail in arcs[k] for i in before[tail]})
        result.append(dict(id=k, line=node["line"], byteOffset=node["byteOffset"],
                           reads=sorted(uses[k]),writes=sorted(defs[k]),liveIn=before[k],liveOut=after))
    return dict(complete=True,reasons=[],variables=variables,blocks=result)


def _pos(start, width=1):
    return dict(line=1, byteOffset=dict(start=start, end=start+width))


def _symbol(i, reads=(), writes=()):
    # Duplicate spellings exercise declaration identity across lexical regions.
    return dict(name="tone"+str(i%3),declaration=_pos(3*i),kind="local",stable=False,
                reads=[_pos(x) for x in reads],writes=[_pos(x) for x in writes])


def _case(key, spans, arcs, variables, why=None, *, sr=(), gr=()):
    nodes = [dict(id=i,kind="statement",syntax="line",reachable=True,**_pos(*span))
             for i,span in enumerate(spans)]
    g = dict(complete=not gr,reasons=list(gr),blocks=nodes,
             edges=[{"from":a,"to":b,"kind":"next"} for a,b in arcs])
    s = dict(complete=not sr,reasons=list(sr),symbols=variables)
    return dict(case=key, symbols=s, graph=g, refusal=why)


def graphs():
    """Abstract CFG probes include boundaries above the public front end."""
    def slots(n):
        return [(64*i,64) for i in range(n)]

    def chain(n):
        return [(i,i+1) for i in range(n-1)]

    yield _case("empty-access",slots(2),[(0,1)],[])
    yield _case("loop-kill",slots(5),[(0,1),(1,2),(2,1),(1,3),(3,4)],
                [_symbol(0,[147,204],[69]),_symbol(1,[204],[204]),_symbol(2,[12],[151])])
    yield _case("island",slots(6),[(0,1),(0,2),(1,3),(2,3),(4,5),(5,4),(2,3)],
                [_symbol(0,[197],[68]),_symbol(1,[333],[284]),_symbol(2,[],[4])])
    yield _case("same-spelling",slots(4),[(2,3),(0,1),(0,2),(1,3)],
                [_symbol(i,[195+i],[67+i if i%2==0 else 138+i]) for i in range(8)])
    yield _case("ownership",[(1,0),(1,80),(10,15),(10,15),(15,15),(76,1)],
                [(0,1),(1,2),(2,3),(3,4),(4,5)],
                [_symbol(0,[10,24,25,76],[16]),_symbol(1,[4],[76]),_symbol(2,[10,10],[10])])
    yield _case("outside",[(0,0),(5,7)],[(0,1)],[_symbol(0,[2])],OUTSIDE)
    yield _case("incomplete-s",slots(2),[(0,1)],[],INCOMPLETE,sr=("ambiguous",))
    yield _case("incomplete-g",slots(2),[(0,1)],[],INCOMPLETE,gr=("unknown exit",))
    yield _case("diagnostics",slots(513),[],[],INCOMPLETE,
                sr=("first","shared"),gr=("shared","last"))
    for n in (512,513):
        yield _case(f"blocks-{n}",slots(n),chain(n),[_symbol(0,[64*n-3])],SIZE if n>512 else None)
    for n in (128,129):
        yield _case(f"declarations-{n}",slots(8),chain(8),
                    [_symbol(i,[256+i],[64+i]) for i in range(n)], SIZE if n>128 else None)
    for extra in (0,1):
        # 250 locations times 2000 accesses reaches the exact original budget.
        reads = [64*(i%250)+i//250 for i in range(2000+extra)]
        yield _case("ownership-budget-"+str(extra),slots(250),chain(250),
                    [_symbol(0,reads)], LOCATION if extra else None)
    for extra in (0,1):
        # With no variables there is exactly one worklist visit per block.
        # n + n(n-1) = 65536, one more distinct edge exceeds the budget.
        arcs = [(i,j) for i in range(256) for j in range(256) if i!=j]
        if extra:
            arcs.append((0,0))
        yield _case("iteration-budget-"+str(extra),slots(256),arcs,[],ITERATIONS if extra else None)


def expected(case):
    s,g = case["symbols"],case["graph"]
    return rejection(s,g,case["refusal"]) if case["refusal"] else truth(s,g)

