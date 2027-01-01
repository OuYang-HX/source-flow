"""Demand comes from one signed integer. Supply comes only from written positions."""
from hashlib import sha256
import json

from .decision_errors import Unsupported
from .direct_calls import _POSITIONAL_LIMIT

_NOTE = ("one position per explicit argument after a fixed prefix, with no expansion, "
         "hidden argument or side effect on the count")


def _digest(data):
    return sha256(json.dumps(data,sort_keys=True,separators=(",",":")).encode()).hexdigest()


def _policy(tail,numeric):
    return _digest([tail["fixed"],tail["countIndex"],numeric["unit"],numeric["extra"],numeric["parameter"]])


def _receipt(f,tail):
    return _digest([tail["fixed"],tail["countIndex"],tail["positions"],tail["policyTag"],
                    f["site"],f["nodes"],f["tests"],f["assumptions"],f["comparison"]])


def select(args,contract,*,terms=False):
    fixed,index = contract["fixed"],contract["countIndex"]
    if len(args)<fixed:
        raise Unsupported("missing fixed argument of a counted tuple")
    # SQL already checked separators before unwrapping terms. The ordinary
    # call reader rejects named, spread and packed arguments separately.
    if not terms:
        parts = [n for n in args[0].parent.children if not n.is_extra][1:-1]
        if parts and parts[-1].type==",":
            parts.pop()
        if (len(parts)!=2*len(args)-1 or tuple(parts[::2])!=args
                or any(n.type!="," for n in parts[1::2])):
            raise Unsupported("ambiguous argument boundaries")
    return args[index],dict(fixed=fixed,countIndex=index,positions=[list(n.byte_range) for n in args])


def attach(f,tail,contract):
    f["assumptions"].append(_NOTE)
    f["numeric"]["available"] = contract["available"]
    f["tail"] = tail
    tail["policyTag"] = _policy(tail,f["numeric"])
    tail["evidenceTag"] = _receipt(f,tail)


def verify(f):
    # _relation has checked the selected argument DAG and the two tests for
    # every caller. Bind that proof to the exact count position and suffix.
    from .review_observations import _margins
    t = f.get("tail")
    if type(t) is not dict or t.keys()!={"fixed","countIndex","positions","policyTag","evidenceTag"}:
        return False
    positions,fixed,index = t["positions"],t["fixed"],t["countIndex"]
    if (type(positions) is not list or type(fixed) is not int or type(index) is not int
            or not 0<=index<fixed<=len(positions)<=_POSITIONAL_LIMIT
            or type(t["policyTag"]) is not str or len(t["policyTag"])!=64
            or f["assumptions"][-1]!=_NOTE):
        return False
    span = f["site"]["byteOffset"]
    end = span["start"]
    for p in positions:
        if (type(p) is not list or len(p)!=2 or any(type(i) is not int for i in p)
                or not end<p[0]<p[1]<span["end"]):
            return False
        end = p[1]
    a,b = positions[index]
    if f["nodes"][0]["site"]["byteOffset"]!=dict(start=a,end=b):
        return False
    try:
        if t["evidenceTag"]!=_receipt(f,t):
            return False
    except (TypeError, ValueError, RecursionError):
        return False
    if "numeric" not in f:
        return True
    info = f["numeric"]
    if (type(info) is not dict or type(info.get("available")) is not int
            or info["available"]!=len(positions)-fixed or not _margins("tail",info,1)):
        return False
    return (t["policyTag"]==_policy(t,info) and
            info["residual"]==info["available"]-info["extra"]-info["unit"]*info["ranges"][0][1])
