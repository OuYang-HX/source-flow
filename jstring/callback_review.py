"""Replay same-run identities before deferring a negative callback question."""
from . import callback_bindings as bindings, normal_paths
from .review_observations import _point
from .shape_schema import digest


def brief(f):
    if not f["matching"]:
        return []
    i = f["matching"][0]
    path = next(p for p in f["paths"] if i in p["rows"])
    if f["model"]=="callback-operation":
        sites = path["events"][0]["sites"]
        return [dict(role="callback",row=i,sites=[dict(line=f["scope"]["line"],
                     byteOffset=f["scope"]["byteOffset"])],omittedCalls=0),
                dict(role="operation",row=i,sites=sites[:3],omittedCalls=max(0,len(sites)-3))]
    idx,events = path["selected"],path["events"]
    partner = bindings.other(events,idx)
    return [dict(role=role,row=i,sites=e["sites"][:3],omittedCalls=max(0,len(e["sites"])-3))
            for role,e in (("selected",events[idx]),("other",events[partner]))]


def _absent(f,side,path):
    if normal_paths.checked(f,side,path,bindings.OPERATIONS,detached=True) is None:
        return False
    at = f["scope"]["byteOffset"]
    owner = f["owner"]["byteOffset"]
    return ((at["end"]<=owner["start"] or at["start"]>=owner["end"])
            and f["inputs"]==2 and f["reached"]==[0,1] and all(type(i) is int for i in f["reached"])
            and f.get("evidence")==[] and all(p["events"]==[] for p in f["paths"])
            and f["evidenceTag"]==digest({k:v for k,v in f.items() if k!="evidenceTag"}))


def _valid(f,side,path):
    prev = normal_paths.checked(f,side,path,bindings.ASSUMPTIONS)
    if prev is None or f.get("evidence")!=[]:
        return False
    span = f["site"]["byteOffset"]
    seen,callbacks,active,channels = {},{},[],set()
    owner = f["owner"]["byteOffset"]
    for part in f["paths"]:
        events = part["events"]
        stop = part["exit"]
        end = stop["byteOffset"]["start"] if stop else owner["end"]
        last = prev
        for event in events:
            sites,ref,ch = event["sites"],event["callback"],event["channel"]
            if (type(ch) is not int or not 0<=ch<bindings.branches._MAX_EVENTS or not _point(ref,path)
                    or not 1<=len(sites)<=7 or not all(_point(site,path) for site in sites)):
                return False
            at = ref["byteOffset"]
            if not (at["end"]<=owner["start"] or at["start"]>=owner["end"]):
                return False
            if callbacks.setdefault(at["start"],ref)!=ref:
                return False
            channels.add(ch)
            outer = sites[0]["byteOffset"]
            if not last<=outer["start"]<outer["end"]<=end:
                return False
            last = outer["start"]
            key = tuple((s["byteOffset"]["start"],s["byteOffset"]["end"]) for s in sites)
            if len(set(key))!=len(key) or seen.setdefault(key,event)!=event:
                return False
        idx = bindings.selected(events,span)
        if type(part["selected"]) is not type(idx) or part["selected"]!=idx:
            return False
        if idx is not None:
            if bindings.other(events,idx) is not None:
                return False
            active.extend(part["rows"])
    return (active and sorted(active)==f["reached"] and all(type(i) is int for i in f["reached"])
            and channels==set(range(len(channels)))
            and f["evidenceTag"]==digest({k:v for k,v in f.items() if k!="evidenceTag"}))


def verify(f,side,path):
    try:
        replay = _absent if f["model"]=="callback-operation" else _valid
        if replay(f,side,path):
            return None,(f["model"],f["policyTag"])
    except (KeyError,TypeError,ValueError,RecursionError):
        pass
    return "unverified",None
