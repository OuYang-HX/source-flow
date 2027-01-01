"""Re-evaluate a bounded exception-origin DAG before deferring a negative."""
from itertools import product

from .event_order import _Unknown
from .exception_calls import ASSUMPTIONS, BOUNDARY, DEPTH, FRAMES, LIMIT, STEPS, nested_project, project
from .handle_unwind import LANGUAGES
from .review_inputs import _member, _site
from .review_observations import _point
from .review_queue import _clear
from .shape_schema import digest

_RETURN = object()


def _require(ok):
    if not ok:
        raise ValueError("invalid call origin")


def _route(value):
    return (type(value) is list and 1<=len(value)<=DEPTH+1 and
            all(type(x) is int and 0<=x<LIMIT for x in value))


def _frame(frame,frames,index,path,seen,depths):
    _require(_clear(frame) and _point(frame.get("unit"),path))
    unit,inputs,actions = frame["unit"],frame["inputs"],frame["actions"]
    _require(type(inputs) is list and len(inputs)<=4 and all(type(n) is int and n in (0,1) for n in inputs)
             and type(actions) is list and len(actions)<=LIMIT)
    prev,limit = (unit["byteOffset"][k] for k in ("start","end"))
    pending,stack,active,depth = None,[],[],0
    for i,event in enumerate(actions):
        _require(_clear(event) and _point(event.get("site"),path))
        kind,span = event["kind"],event["site"]["byteOffset"]
        at = span["end"] if kind=="end" else span["start"]
        _require((prev<at<=limit or kind=="end" and prev==at) and span["end"]<=limit)
        _require(not stack or span["end"]<=stack[-1][0]["byteOffset"]["end"])
        while active and active[-1][0]<=at:
            active.pop()
        prev = at
        if kind=="catch":
            _require(_route(pending))
            active.append((span["end"],pending))
            pending = None
        elif kind=="finally":
            _require(len(stack)<8)
            stack.append((event["site"],pending))
            if _route(pending):
                active.append((span["end"],pending))
            pending = None
        elif kind=="end":
            _require(stack and stack[-1][0]==event["site"])
            _,saved = stack.pop()
            if pending is None:
                pending = saved
        else:
            _require(pending is None)
            if kind=="test":
                p,equal,taken = event["parameter"],event["equal"],event["taken"]
                _require(type(p) is int and 0<=p<len(inputs) and type(equal) is bool
                         and taken is ((inputs[p]==0)==equal))
            elif kind=="return":
                pending = _RETURN
            elif kind=="throw":
                pending = [i]
            elif kind=="again":
                _require(active and _route(event["origin"]) and event["origin"]==active[-1][1])
                pending = active[-1][1]
            elif kind=="call":
                ref,sources = event["child"],event["sources"]
                _require(type(ref) is int and 0<=ref<index and type(sources) is list and len(sources)<=4
                         and all(type(s) is int and -2<=s<len(inputs) for s in sources))
                child = frames[ref]
                _require(child["inputs"]==[inputs[s] if s>=0 else int(s==-2) for s in sources])
                depth = max(depth,1+depths[ref])
                seen.add(ref)
                if child["result"] is not None:
                    pending = [i,*child["result"]]
            else:
                _require(False)
    _require(not stack and depth<=DEPTH)
    if pending is _RETURN:
        pending = None
    _require(frame["result"]==pending and (pending is None or _route(frame["result"])))
    return depth


def verify(f,side,path):
    try:
        site,owner = f["site"],f["owner"]
        entry,nested = f.get("entry",owner),"entry" in f
        notes = list(BOUNDARY if nested else ASSUMPTIONS)
        if nested:
            key = f["entryKey"]
            _require(_site(entry) and entry["file"]==path and type(key) is str and len(key)==64
                     and all(c in "0123456789abcdef" for c in key) and type(f["visits"]) is list
                     and all(type(v) is int and 0<=v<=2 for v in f["visits"]))
        else:
            _require("visits" not in f and "entryKey" not in f)
        if "receiver" in f:
            from .current_instance import NOTE
            scope = f["receiverSite"]
            _require(nested and side["language"]=="java" and f["receiver"]=="exact" and _site(scope)
                     and _member(scope,owner) and _member(scope,entry))
            notes.append(NOTE)
        else:
            _require("receiverSite" not in f)
        _require(side["language"] in LANGUAGES and _point(side,path) and _site(owner)
                 and owner["file"]==path and _member(owner,site) and site["line"]==side["line"]
                 and side["matchByteOffset"]==side["byteOffset"]==site["byteOffset"]
                 and f["assumptions"]==notes and f["branches"]=="zero-tests"
                 and type(f["sourceSteps"]) is int and 0<f["sourceSteps"]<=8192)
        frames,roots,count = f["frames"],f["roots"],f["inputs"]
        _require(type(frames) is list and 1<=len(frames)<=FRAMES and type(count) is int
                 and count in (1,2,4,8,16) and type(roots) is list and len(roots)==count
                 and all(type(i) is int and 0<=i<len(frames) for i in roots))
        seen,depths,total,keys = set(roots),[],0,set()
        for i,frame in enumerate(frames):
            depths.append(_frame(frame,frames,i,path,seen,depths))
            if "receiver" in f:
                _require(_member(scope,dict(file=path,**frame["unit"])))
            key = frame["unit"]["byteOffset"]["start"],tuple(frame["inputs"])
            total += len(frame["actions"])
            _require(key not in keys and total<=STEPS)
            keys.add(key)
        _require(len(seen)==len(frames))
        for k,bits in zip(roots,product((0,1),repeat=count.bit_length()-1),strict=True):
            unit = frames[k]["unit"]
            _require(dict(file=path,**unit)==entry and frames[k]["inputs"]==list(bits))
        expected = nested_project(f,site,owner) if nested else project(f,site)
        _require(expected["comparison"]=="absent" and all(f[k]==v for k,v in expected.items())
                 and all(type(i) is int for k in ("reached","propagated","matching","exceptional") for i in f[k])
                 and f["evidenceTag"]==digest({k:v for k,v in f.items() if k!="evidenceTag"}))
        return None,("exception-escape",count,f.get("entryKey"),f.get("receiver"))
    except (KeyError,TypeError,ValueError,IndexError,_Unknown,RecursionError):
        return "unverified",None
