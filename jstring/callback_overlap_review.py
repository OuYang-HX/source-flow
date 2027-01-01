"""Recheck both input partitions and the ordered protection changes for a negative."""
from . import callback_overlap as paired,normal_paths
from .decision_errors import Unsupported
from .event_order import _Unknown
from .review_inputs import _member,_site
from .review_observations import _point
from .review_queue import _clear
from .shape_schema import digest


def _require(test):
    if not test:
        raise ValueError("unverified paired callback")


def _valid(f,side,path,record,assumptions):
    _require(_clear(record) and record.keys()=={"scope","site","channel","inputs","parameters","paths"}
             and type(record["channel"]) is int and 0<=record["channel"]<paired._KEYS
             and _member(f["owner"],record["site"]) and record["inputs"]==2)
    part = dict(f,**{k:record[k] for k in ("scope","inputs","parameters","paths")})
    start = normal_paths.checked(part,side,path,assumptions,detached=True)
    _require(start is not None)
    scope = record["scope"]["byteOffset"]
    owner = f["owner"]["byteOffset"]
    _require(scope["end"]<=owner["start"] or scope["start"]>=owner["end"])
    for branch in record["paths"]:
        end = branch["exit"]["byteOffset"]["start"] if branch["exit"] else scope["end"]
        prior = start
        seen = set()
        for event in branch["events"]:
            sites = event["sites"]
            _require(event["role"] in paired.roles(f) and type(event["key"]) is int
                     and -1<=event["key"]<paired._KEYS and 1<=len(sites)<=7
                     and all(_point(s,path) for s in sites))
            positions = tuple((s["byteOffset"]["start"],s["byteOffset"]["end"]) for s in sites)
            _require(len(set(positions))==len(sites) and positions not in seen
                     and prior<=positions[0][0]<positions[0][1]<=end)
            prior = positions[0][0]
            seen.add(positions)


def verify(f,side,path):
    try:
        field,notes,solve = paired.semantics(f["model"])
        rows = f["registrations"]
        _require(type(rows) is list and len(rows)==2 and _site(f["owner"]) and _site(f["site"])
                 and type(f["matching"]) is list and not f["matching"] and type(f["inputs"]) is int
                 and f[field] in notes)
        for item in rows:
            _valid(f,side,path,item,notes[f[field]])
        spans = [r["site"]["byteOffset"] for r in rows]
        _require(rows[0]["site"]==f["site"] and rows[0]["channel"]!=rows[1]["channel"]
                 and (spans[0]["end"]<=spans[1]["start"] or spans[1]["end"]<=spans[0]["start"]))
        result = solve(rows,f[field])
        _require(all(f[k]==v for k,v in result.items())
                 and f["evidenceTag"]==digest({k:v for k,v in f.items() if k!="evidenceTag"}))
        return None,(f["model"],f[field],f["policyTag"])
    except (KeyError,IndexError,TypeError,ValueError,RecursionError,_Unknown,Unsupported):
        return "unverified",None


def brief(f):
    if not f["matching"]:
        return []
    row = f["matching"][0]
    answer = []
    for item,index,bit in zip(f["registrations"],f["witnesses"][row],(row>>1,row&1),strict=True):
        path = next(p for p in item["paths"] if bit in p["rows"])
        event = path["events"][index]
        sites = event["sites"]
        answer.append(dict(row=row,role=event["role"],registrationLine=item["site"]["line"],
                           sites=sites[:3],omittedCalls=max(0,len(sites)-3)))
    if f["model"]=="callback-interrupt":
        gap,last = f["windows"][row]
        path = next(p for p in f["registrations"][0]["paths"] if (row>>1) in p["rows"])
        answer[0].update(afterLine=path["events"][gap]["sites"][-1]["line"],
                         untilLine=path["events"][last]["sites"][-1]["line"])
    return answer
