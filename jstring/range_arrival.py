"""An empty arrival set is meaningful only under the declared input contract."""
from .range_program import Machine, limit, merge


def solve(policy,ev,lang):
    machine = Machine(dict(policy,selection="arrival",argument=0),lang)
    routed = "routes" in ev
    possible = 0
    first = skipped = None
    pieces,counts = [],[]
    for index,frames in enumerate(ev.get("routes",[()])):
        def witness(x):
            return dict(route=index,input=x) if routed else dict(input=x)

        rows = machine.parts(ev["program"],frames)
        low,high = ((0,0) if frames and not frames[0]["parameters"] else
                    (policy["minParameter"],policy["maxParameter"]))
        possible += high-low+1
        reached = 0
        cursor = low
        for a,b,_ in merge((a,b,None) for a,b,_ in rows):
            if first is None:
                first = witness(a)
            if cursor<a and skipped is None:
                skipped = witness(cursor)
            cursor = b+1
            reached += b-a+1
            pieces.append([index,a,b,"reached"] if routed else [a,b,"reached"])
            limit(len(pieces)<=512)
        if cursor<=high and skipped is None:
            skipped = witness(cursor)
        counts.append(reached)
    total = sum(counts)
    extra = dict(reachedByRoute=counts) if routed else {}
    return dict(property="unreachable",comparison="absent" if total else "present",
                reached=total,notReached=possible-total,
                firstReached=first,firstNotReached=skipped,pieces=pieces,**extra)
