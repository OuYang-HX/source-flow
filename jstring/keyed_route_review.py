"""Validate source coordinates, closed bindings and the entire acyclic key program."""
from . import keyed_calls as calls,keyed_states
from .keyed_protocol import NOTES
from .keyed_review import _require
from .review_inputs import _site,_member
from .review_observations import _point


def check(f,side,path,machine):
    program,site = f["program"],f["site"]
    _require(type(program) is list and 1<=len(program)<=calls.FUNCTIONS
             and _site(site) and site["file"]==path and _point(side,path)
             and side["byteOffset"]==site["byteOffset"]==side.get("matchByteOffset")
             and side["line"]==site["line"] and f["entry"]==program[0]["scope"]
             and f["assumptions"]==[*NOTES,calls.NOTE] and f["branches"]=="zero-tests"
             and type(f["inputs"]) is int and type(f["matching"]) is list and not f["matching"]
             and type(f["visits"]) is list and all(type(n) is int for n in f["visits"]))
    scopes,arities = [],[]
    for proc in program:
        scope,params = proc["scope"],proc["parameters"]
        _require(proc.keys()=={"scope","parameters","body"} and _site(scope) and scope["file"]==path
                 and type(params) is list and len(params)<=8)
        arities.append(len(params))
        start,end = span(scope)
        _require(all(end<=a or start>=b for a,b in scopes))
        scopes.append((start,end))
        for p in params:
            _require(_point(p,path) and start<span(p)[0]<span(p)[1]<end)
            start = span(p)[1]
    remaining = calls.STEPS
    selected = 0
    targets = [set() for _ in program]
    def block(owner,steps,start,end,depth):
        nonlocal remaining,selected
        _require(depth<=8 and type(steps) is list and len(steps)<=remaining)
        remaining -= len(steps)
        n = arities[owner]
        for item in steps:
            role,at = item["role"],item["site"]
            _require(_point(at,path) and start<=span(at)[0]<span(at)[1]<=end)
            a,start = span(at)
            fields = {"site","role"}
            if role=="test":
                fields.update(("equal","parameter","yes","no"))
                _require(type(item["equal"]) is bool and type(item["parameter"]) is int
                         and 0<=item["parameter"]<n)
                mid = block(owner,item["yes"],a+1,start,depth+1)
                block(owner,item["no"],mid,start,depth+1)
            elif role!="return":
                fields.add("args")
                args = item["args"]
                _require(type(args) is list and len(args)<=8
                         and all(type(k) is int and -n<=k<keyed_states.MAX_KEYS for k in args))
                if role=="call":
                    fields.add("target")
                    other = item["target"]
                    _require(type(other) is int and 0<=other<len(program) and len(args)==arities[other])
                    targets[owner].add(other)
                else:
                    _require(role in ("transition","selected","use") and len(args)==1)
                    if role=="transition":
                        fields.add("operation")
                        _require(type(item["operation"]) is int and 0<=item["operation"]<len(machine["transitions"]))
                    if role=="selected":
                        selected += 1
                        _require(site==dict(file=path,**at) and _member(program[owner]["scope"],site))
            _require(item.keys()==fields)
        return start

    for i,proc in enumerate(program):
        params = proc["parameters"]
        block(i,proc["body"],span(params[-1])[1] if params else scopes[i][0]+1,scopes[i][1],0)
    _require(selected==1)
    calls.check_depth(targets)
    return calls.summarize(program,machine)


def span(site):
    return site["byteOffset"]["start"],site["byteOffset"]["end"]
