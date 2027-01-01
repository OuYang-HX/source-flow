"""Replay key alias partitions and all possible final states before exclusion."""
from . import handle_typestate,keyed_protocol,keyed_states,normal_paths
from .decision_errors import Exhausted
from .event_order import _Unknown
from .review_observations import _point
from .shape_schema import digest


def _require(ok):
    if not ok:
        raise ValueError("incomplete keyed protocol evidence")


def _history(f,branch,path,start):
    site = f["site"]["byteOffset"]
    stop = branch["exit"]
    limit = stop["byteOffset"]["start"] if stop else site["end"]
    _require(limit<=site["end"] and (not stop or stop["byteOffset"]["end"]<site["start"]))
    seen = set()
    events = branch["events"]
    for event in events:
        fields = {"role","key","sites"}
        if event["role"]=="transition":
            fields.add("operation")
            op = event["operation"]
            _require(type(op) is int and 0<=op<len(f["machine"]["transitions"]))
        else:
            _require(event["role"]=="use")
        sites = event["sites"]
        _require(event.keys()==fields and type(event["key"]) is int
                 and -len(f["parameters"])<=event["key"]<keyed_states.MAX_KEYS
                 and 1<=len(sites)<=7 and all(_point(s,path) for s in sites))
        spans = tuple((s["byteOffset"]["start"],s["byteOffset"]["end"]) for s in sites)
        _require(len(set(spans))==len(spans) and spans not in seen
                 and start<=spans[0][0]<spans[0][1]<=limit)
        seen.add(spans)
        start = spans[0][0]
    if not stop:
        _require(events and events[-1]["role"]=="use" and len(events[-1]["sites"])==1
                 and events[-1]["sites"][0]["byteOffset"]==site)


def verify(f,side,path):
    try:
        machine = f["machine"]
        _require(type(f["policyTag"]) is str and len(f["policyTag"])==64
                 and type(machine) is dict and machine.keys()=={"transitions","second","allowed"}
                 and machine["second"] is False and handle_typestate._table(machine["transitions"],False,machine["allowed"])
                 and type(f["stateMasks"]) is list and all(type(v) is int for v in f["stateMasks"]))
        if any(k in f for k in ("program","entry","visits")):
            from .keyed_route_review import check
            _require(not any(k in f for k in ("owner","paths","parameters")))
            result = check(f,side,path,machine)
        else:
            start = normal_paths.checked(f,side,path,keyed_protocol.NOTES)
            _require(start is not None)
            for branch in f["paths"]:
                _history(f,branch,path,start)
            result = keyed_states.summarize(machine,f["paths"],len(f["parameters"]))
        _require(all(f[k]==v for k,v in result.items())
                 and f["evidenceTag"]==digest({k:v for k,v in f.items() if k!="evidenceTag"}))
        return None,(f["model"],f["policyTag"])
    except (KeyError,IndexError,TypeError,ValueError,RecursionError,Exhausted,_Unknown):
        return "unverified",None


def brief(fact):
    info = dict(inputs=fact["inputs"],stateMasks=list(fact["stateMasks"]),
                matching=list(fact["matching"]),witness=fact["witness"])
    if "program" in fact:
        info.update(entryLine=fact["entry"]["line"],visits=list(fact["visits"]),routines=len(fact["program"]))
    return info
