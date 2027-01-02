"""Change-only queues over independently replayed integer observations."""
from functools import partial

from .observation_names import INTEGER_CHANGES
from .range_comparison import compare
from .review_questions import select_question


def _routes(f):
    """Use a chain of named declarations. Two calls along the same chain collide."""
    result = {}
    keys = ("sourceFile","sourceName","targetFile","targetName","expected")
    for index,route in enumerate(f["routes"]):
        key = tuple((len(s["parameters"]),*(s.get(k) for k in keys)) for s in route)
        if key in result:
            return None
        result[key] = index
    return result


def _compare(old,new,policy):
    if not all(old.get(k)==new.get(k) for k in ("argumentIndex","context","extent","operator","beforeUsize")):
        return None
    if "domains" in policy:
        from .integer_contract import size
        lo,hi = 0,size(policy)-1
    else:
        lo,hi = policy["minParameter"],policy["maxParameter"]
    if "routes" not in old:
        return compare(old["pieces"],new["pieces"],lo,hi)
    if policy["callers"]!="snapshot" and (len(old["routes"])!=1 or len(new["routes"])!=1):
        return None
    before,after = _routes(old),_routes(new)
    if before is None or after is None or before.keys()!=after.keys():
        return None
    totals = dict.fromkeys(("added","removed","different","same","neither"),0)
    pairs = []
    first = None
    for key in sorted(before):
        i,j = before[key],after[key]
        empty = not old["routes"][i][0]["parameters"]

        def pieces(f,index):
            return [[0,0,*p[3:]] if empty else p[1:] for p in f["pieces"] if p[0]==index]

        start,end = (0,0) if empty else (lo,hi)
        diff = compare(pieces(old,i),pieces(new,j),start,end)
        if diff["first"] is not None and empty:
            diff["first"]["input"] = None
        if len(before)==1:
            return diff
        if first is None and diff["first"] is not None:
            first = dict(diff["first"],beforeRoute=i,afterRoute=j)
        pairs.append(dict(beforeRoute=i,afterRoute=j,**{k:diff[k] for k in totals}))
        for k in totals:
            totals[k] += diff[k]
    return dict(**totals,first=first,routePairs=pairs)


def select_changes(report,question,changes=None):
    name = INTEGER_CHANGES[question]
    if name=="condition_state":
        from .condition_state import check
    elif name=="integer_contract":
        from .integer_contract import check
    else:
        from .guarded_range import check

    def delta(item):
        old,new = (item[s]["facts"][name] for s in ("before","after"))
        policy = new["policy"]
        routed = "callers" in policy
        if policy.get("basis")=="return":
            old,new = (dict(f,pieces=f["checkPieces"]) for f in (old,new))
        result = _compare(old,new,policy)
        if result is None:
            return "alignment"
        if result["first"] is None:
            return None
        if changes is not None:
            kind = ("return-check" if policy.get("basis")=="return" else
                    "arguments" if name=="integer_contract" else
                    "arrival" if policy.get("property")=="unreachable" else "truth" if name=="condition_state" else
                    {"where":"admission","divisor":"divisor","element":"index"}.get(policy["selection"],"value"))
            if "observer" in policy:
                from .range_visits import first_change
                first_change(result["first"])
                kind = "visits"
            order = ("named-routes" if "routePairs" in result else "column" if "column" in policy else
                     "single-route" if routed else "parameter")
            if name=="integer_contract":
                index = result["first"].pop("input")
                inputs = []
                for a,b in reversed(policy["domains"]):
                    index,remainder = divmod(index,b-a+1)
                    inputs.append(a+remainder)
                result["first"]["inputs"] = inputs[::-1]
                if not routed:
                    order = "parameters"
            changes[id(item)] = dict(result,alignment=order,observation=kind)
        return "reachability" if result["added"] or result["removed"] else "value"

    from .guarded_range import comparison_notes
    return select_question(report,name,question,partial(check,change=True),compare=delta,
                           assumptions=comparison_notes if name!="integer_contract" else None)
