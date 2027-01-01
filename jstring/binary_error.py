"""Absolute difference at a single argument under a declared floating model."""
from . import binary_value as bv
from .arguments import _at
from .binary_source import FORMATS, LANGS, MAX_STEPS, WIDE, Program
from .decision_errors import Exhausted, Unsupported
from .direct_calls import IndexLimit, Unresolved
from .event_order import _Unknown
from .shape_schema import digest, need
from .sql_projection import _Budget as SQLBudget, _Unknown as SQLUnknown
from .structure import SyntaxIndexExhausted

ASSUMPTIONS = [
    "valid ordinary source and direct pure helpers in a closed snapshot, normal observation",
    "uniform declared binary format, nearest ties to even at each decimal literal and operation",
    "finite values without fused operations or excess precision, signed zeros equal by value",
    "absolute difference from exact rational arithmetic strictly greater than the supplied tolerance"]

SQL = ["ordinary PostgreSQL projection with builtin real or double precision and no overloaded operations",
       "only the selected output, assuming normal evaluation of the remaining query",*ASSUMPTIONS[1:]]


def bind(obj):
    from .contracts import _shape, _require, _int
    extra = ()
    if "selection" in obj or "dialect" in obj:
        _require(obj.get("selection")=="columns" and obj.get("dialect")=="postgresql",
                 "expected PostgreSQL output columns")
        extra = ("selection","dialect")
    _shape(obj,"model","format","index","tolerance",*extra)
    _int(obj["index"],0,7)
    tol = obj["tolerance"]
    _require(type(obj["format"]) is str and obj["format"] in FORMATS
             and type(tol) is str and 1<=len(tol)<=128,"expected a binary format and decimal tolerance")
    try:
        bv.decimal(tol)
    except (Unsupported,Exhausted):
        _require(False,"expected a bounded nonnegative decimal tolerance")
    return describe,dict(obj)


def _slice(history,last):
    needed,remap,steps = {last},{},[]
    for i in range(last,-1,-1):
        if i in needed:
            needed.update(history[i]["sources"])
    for i in sorted(needed):
        step = history[i]
        remap[i] = len(steps)
        steps.append(dict(step,sources=[remap[k] for k in step["sources"]]))
    return steps


def describe(callers,file,node,lang,*,contract,_plans=None):
    fmt,index = contract["format"],contract["index"]
    f = dict(kind="argument-policy",model="binary-error",format=fmt,index=index,status="unsupported",
             comparison="unknown",complete=False,reasons=[],assumptions=list(ASSUMPTIONS))
    sql = "selection" in contract
    if sql:
        f.update(selection="columns",dialect="postgresql",assumptions=list(SQL))
    try:
        need(sql==(lang=="sql"),"mismatched floating-point language")
        key = "floating-argument",file,node,lang,fmt,index
        saved = _plans.get(key) if _plans is not None else None
        if saved is None:
            if sql:
                from .binary_sql import Columns
                run = Columns(callers,file,node,lang,FORMATS[fmt])
            else:
                run = Program(callers,file,node,lang,FORMATS[fmt])
            result = run.execute(run.owner,index=index)
            saved = dict(site=_at(file,node),argument=_at(file,run.args[index]),owner=_at(file,run.owner),
                         calls=run.calls,steps=_slice(run.history,result.step),sourceSteps=run.work),result
            if _plans is not None:
                if len(_plans)>=8:
                    _plans.pop(next(iter(_plans)))
                _plans[key] = saved
        # Repeated tolerances can share the private arithmetic, not a public
        # container or the comparison itself.
        fields,result = saved
        if _plans is not None:
            from copy import deepcopy
            fields = deepcopy(fields)
        difference = bv.bounded(result.stored-result.exact)
        tolerance = bv.decimal(contract["tolerance"])
        margin = bv.direction(abs(difference)-tolerance)
        f.update(**fields,direction=bv.direction(difference),zeroTolerance=not tolerance,margin=margin,
                 complete=True,status="solved",policyTag=digest(contract),
                 comparison="present" if margin>0 else "absent")
        f["evidenceTag"] = digest(f)
    except (SQLBudget,Exhausted,IndexLimit,SyntaxIndexExhausted,RecursionError) as exc:
        f.update(status="exhausted",reasons=[str(exc) or "floating arithmetic limit exceeded"])
    except (SQLUnknown,Unsupported,_Unknown,Unresolved) as exc:
        f.update(reasons=[str(exc) or "unverified floating arithmetic"])
    return f


def brief(f):
    return dict(model=f["model"],index=f["index"],format=f["format"],direction=f["direction"],
                margin=f["margin"],zeroTolerance=f["zeroTolerance"],calls=len(f["calls"]),
                steps=len(f["steps"]),rounded=sum(s["rounding"]!=0 for s in f["steps"]),
                **({"selection":"columns","dialect":"postgresql"} if "selection" in f else {}))


def _sign(value):
    return type(value) is int and -1<=value<=1


def verify(f,side,path):
    from .review_inputs import _member, _site
    from .review_observations import _point
    from .review_queue import _clear
    if f.get("comparison")=="present":
        return "precision",None
    try:
        fmt,index,steps = f["format"],f["index"],f["steps"]
        site,owner = f["site"],f["owner"]
        lang = side["language"]
        if lang=="sql":
            need(f["selection"]=="columns" and f["dialect"]=="postgresql" and f["assumptions"]==SQL
                 and owner==site and f["calls"]==[])
        else:
            need("selection" not in f and "dialect" not in f and lang in LANGS and f["assumptions"]==ASSUMPTIONS
                 and _site(owner) and _member(owner,site) and (lang not in WIDE or fmt=="binary64"))
        need(fmt in FORMATS and type(index) is int and 0<=index<=7
             and _point(side,path) and _site(owner) and owner["file"]==path
             and _member(site,f["argument"]) and site["line"]==side["line"]
             and site["byteOffset"]==side["byteOffset"]==side["matchByteOffset"]
             and type(f["sourceSteps"]) is int and 0<f["sourceSteps"]<=2048
             and type(steps) is list and 1<=len(steps)<=MAX_STEPS
             and type(f["calls"]) is list and len(f["calls"])<=64)
        for pair in f["calls"]:
            need(_clear(pair) and all(_site(pair[k]) and pair[k]["file"]==path for k in ("site","target")))
        used = set()
        for i,step in enumerate(steps):
            need(_clear(step) and _site(step["site"]) and step["site"]["file"]==path
                 and _sign(step["rounding"]) and _sign(step["error"]))
            op,refs = step["op"],step["sources"]
            arity = {"literal":0,"copy":1,"negate":1,"+":2,"-":2,"*":2,"/":2}
            need(type(refs) is list and len(refs)==arity[op] and
                 all(type(n) is int and 0<=n<i for n in refs))
            used.update(refs)
            if not refs:
                need(step["rounding"]==step["error"])
            elif len(refs)==1:
                expected = steps[refs[0]]["error"] * (-1 if op=="negate" else 1)
                need(step["rounding"]==0 and step["error"]==expected)
            elif all(steps[n]["error"]==0 for n in refs):
                need(step["rounding"]==step["error"])
        d,m,z = f["direction"],f["margin"],f["zeroTolerance"]
        need(used==set(range(len(steps)-1)) and type(z) is bool and _sign(m) and _sign(d)
             and d==steps[-1]["error"] and (m==abs(d) if z else d!=0 or m==-1)
             and m<=0 and f["comparison"]=="absent" and type(f["policyTag"]) is str
             and len(f["policyTag"])==64
             and digest({k:v for k,v in f.items() if k!="evidenceTag"})==f["evidenceTag"])
        return None,("binary-error",fmt,index,f["policyTag"])
    except (Unsupported,ValueError,TypeError,KeyError,IndexError,RecursionError):
        return "unverified",None
