"""Change-only queues over independently replayed integer observations."""
from functools import partial

from .observation_names import INTEGER_CHANGES
from .range_comparison import compare
from .review_questions import select_question


def _aligned(old,new):
    # A source-order pairing of multiple callers is not evidence of identity.
    if "routes" in old:
        if len(old["routes"])!=1 or len(new["routes"])!=1:
            return False
        def route_key(f):
            keys = ("sourceFile","sourceName","targetFile","targetName","expected")
            return [tuple(step.get(k) for k in keys) for step in f["routes"][0]]
        if route_key(old)!=route_key(new):
            return False
    return all(old.get(k)==new.get(k) for k in ("argumentIndex","context","extent","operator","beforeUsize"))


def select_changes(report,question,changes=None):
    name = INTEGER_CHANGES[question]
    if name=="condition_state":
        from .condition_state import check
    else:
        from .guarded_range import check

    def delta(item):
        old,new = (item[s]["facts"][name] for s in ("before","after"))
        if not _aligned(old,new):
            return "alignment"
        policy = new["policy"]
        routed = "callers" in policy

        def pieces(f):
            return [p[1:] for p in f["pieces"]] if routed else f["pieces"]

        result = compare(pieces(old),pieces(new),policy["minParameter"],policy["maxParameter"])
        if result["first"] is None:
            return None
        if changes is not None:
            kind = ("arrival" if policy.get("property")=="unreachable" else "truth" if name=="condition_state" else
                    {"where":"admission","divisor":"divisor","element":"index"}.get(policy["selection"],"value"))
            if "observer" in policy:
                from .range_visits import first_change
                first_change(result["first"])
                kind = "visits"
            order = "column" if "column" in policy else "single-route" if routed else "parameter"
            changes[id(item)] = dict(result,alignment=order,observation=kind)
        return "reachability" if result["added"] or result["removed"] else "value"

    return select_question(report,name,question,partial(check,change=True),compare=delta)
