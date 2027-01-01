"""Compare two arrivals under a declared finite choice of input coordinates."""
from itertools import product
from math import prod

from .arguments import _at
from .choice_program import Program
from .decision_errors import Exhausted, Unsupported
from .direct_calls import IndexLimit, Unresolved
from .event_order import _Unknown
from .name_checks import _check
from .shape_schema import digest
from .structure import SyntaxIndexExhausted
from .sql_projection import _Unknown as SQLUnknown, _Budget as SQLBudget

_ASSUMPTIONS = [
    "each position is independently one of its declared small integers, last input varies fastest",
    "ordinary direct calls and exact integer arithmetic, immutable procedure bindings and no hidden effects",
    "only compare two arrivals with equal unselected inputs, change at least one selected argument",
    "at least one resulting tuple must be outside the supplied set, constant values and reach alone do not count"]
_COLUMN_ASSUMPTIONS = [_ASSUMPTIONS[0],
    "one PostgreSQL source row with named nonnull integers, no conversion, catalog lookup or implicit effects",
    *_ASSUMPTIONS[2:]]
_MAX_ROWS = 128


def bind(obj):
    from .contracts import _array, _int, _require, _shape
    optional = ("allowedTuples",) if "allowedTuples" in obj else ()
    if "selection" in obj:
        from .call_contexts import _IDENTIFIER
        entry = obj.get("entry")
        _require(obj["selection"]=="columns" and type(entry) is str and len(entry)<=63
                 and _IDENTIFIER.fullmatch(entry),"expected an explicit input column list")
        optional += ("selection","entry")
    _shape(obj,"model","domains","inputMask","outputMask",*optional)
    domains = []
    for axis in _array(obj["domains"],8):
        values = [_int(x,-32767,32767) for x in _array(axis,8)]
        _require(values and len(set(values))==len(values),"expected distinct integers per domain")
        domains.append(values)
    _require(domains and prod(map(len,domains))<=_MAX_ROWS,"expected 1 to 128 input rows")
    _int(obj["inputMask"],1,(1<<len(domains))-1)
    width = _int(obj["outputMask"],1,255).bit_count()
    allowed = []
    for raw in _array(obj.get("allowedTuples",[]),32):
        row = [_int(x,-32767,32767) for x in _array(raw,width)]
        _require(len(row)==width and row not in allowed,"expected distinct tuples of the selected width")
        allowed.append(row)
    bound = dict(obj,domains=domains)
    if "allowedTuples" in obj:
        bound["allowedTuples"] = allowed
    return describe,bound


def _pairs(radices,mask,classes,admitted):
    """One representative per fixed-input group suffices for all three questions."""
    arrived,skipped = {},{}
    change = policy = reach = None
    for i,row in enumerate(product(*(range(n) for n in radices))):
        fixed = tuple(v for j,v in enumerate(row) if not mask & (1<<j))
        if classes[i] is None:
            skipped.setdefault(fixed,i)
            if reach is None and fixed in arrived:
                reach = [arrived[fixed],i]
            continue
        if reach is None and fixed in skipped:
            reach = [skipped[fixed],i]
        first = arrived.setdefault(fixed,i)
        if classes[first]!=classes[i]:
            change = change or [first,i]
            if classes[first] not in admitted or classes[i] not in admitted:
                policy = policy or [first,i]
    return dict(changeWitness=change,reachWitness=reach,policyWitness=policy,
                comparison="present" if policy else "absent")


def describe(callers,file,node,lang,*,contract,_plans=None):
    result = dict(kind="argument-policy",model="finite-choices",complete=False,status="unsupported",
                  assumptions=list(_ASSUMPTIONS),reasons=[],comparison="unknown")
    try:
        if contract.get("selection")=="columns":
            from .choice_columns import Columns
            plan = Columns(callers,file,node,lang,contract)
            result.update(selection="columns",assumptions=list(_COLUMN_ASSUMPTIONS))
        else:
            plan = Program(callers,file,node,lang)
        axes = contract["domains"]
        mask,out = contract["inputMask"],contract["outputMask"]
        _check(len(plan.params)==len(axes) and out<1<<len(plan.arguments),"input or output arity mismatch")
        selected = [i for i in range(len(plan.arguments)) if out & (1<<i)]
        radices = list(map(len,axes))
        ids,classes = {},[]
        for values in product(*axes):
            row = plan.observe(values)
            if row is None:
                classes.append(None)
            else:
                coords = tuple(row[i] for i in selected)
                classes.append(ids.setdefault(coords,len(ids)))
        _check(ids,"no input reaches the selected call")
        listed = contract.get("allowedTuples",[])
        allowed = set(map(tuple,listed))
        admitted = [i for coords,i in ids.items() if coords in allowed]
        result.update(site=_at(file,node),entry=_at(file,plan.entry),policyTag=digest(dict(contract,allowedTuples=listed)),
                      parameters=[_at(file,p) for p in plan.params],arguments=[_at(file,a) for a in plan.arguments],
                      calls=plan.calls,radices=radices,inputMask=mask,outputMask=out,
                      classes=classes,admitted=admitted,allowedCount=len(allowed),
                      status="solved",complete=True,**_pairs(radices,mask,classes,admitted))
        result["evidenceTag"] = digest(result)
    except (SQLBudget,Exhausted,IndexLimit,SyntaxIndexExhausted,RecursionError) as exc:
        result.update(status="exhausted",reasons=[str(exc) or "finite choice limit exceeded"])
    except (SQLUnknown,_Unknown,Unsupported,Unresolved) as exc:
        result.update(reasons=[str(exc) or "incomplete argument choice"])
    return result


def brief(f):
    return dict(model=f["model"],inputMask=f["inputMask"],outputMask=f["outputMask"],radices=f["radices"],
                reached=len(f["classes"])-f["classes"].count(None),calls=len(f["calls"]),
                different=len(set(f["classes"])-{None}),admitted=len(f["admitted"]),
                changeWitness=f["changeWitness"],policyWitness=f["policyWitness"],reachWitness=f["reachWitness"])


def _valid(f,side,path):
    from .review_dependency import _inside
    from .review_inputs import _member, _site
    from .review_observations import _point
    from .review_queue import _clear
    axes,mask,out = f["radices"],f["inputMask"],f["outputMask"]
    entry,site = f["entry"],f["site"]
    sql = f.get("selection")=="columns"
    if (sql!=(side["language"]=="sql") or f["assumptions"]!=(_COLUMN_ASSUMPTIONS if sql else _ASSUMPTIONS) or type(f["policyTag"]) is not str or len(f["policyTag"])!=64
            or not _point(side,path) or side.get("matchByteOffset")!=side["byteOffset"]
            or not _site(entry) or entry["file"]!=path or not (_member(site,entry) if sql else _member(entry,site))
            or site["line"]!=side["line"] or site["byteOffset"]!=side["byteOffset"]
            or not _inside(entry,f["parameters"]) or not _inside(site,f["arguments"])
            or not sql and f["parameters"][-1]["byteOffset"]["end"]>=site["byteOffset"]["start"]
            or sql and f.get("calls")!=[]
            or type(axes) is not list or len(axes)!=len(f["parameters"])
            or not all(type(r) is int and 1<=r<=8 for r in axes) or prod(axes)>_MAX_ROWS
            or type(mask) is not int or not 0<mask<1<<len(axes)
            or type(out) is not int or not 0<out<1<<len(f["arguments"])
            or type(f["calls"]) is not list or len(f["calls"])>64):
        return False
    for link in f["calls"]:
        if not _clear(link) or any(not _site(link[k]) or link[k]["file"]!=path for k in ("call","target")):
            return False
    classes,admitted,n = f["classes"],f["admitted"],f["allowedCount"]
    if (type(classes) is not list or len(classes)!=prod(axes) or type(admitted) is not list
            or type(n) is not int or not len(admitted)<=n<=32):
        return False
    seen = set()
    for v in classes:
        if v is not None:
            if type(v) is not int or not 0<=v<=len(seen):
                return False
            seen.add(v)
    if (not seen or not all(type(v) is int and v in seen for v in admitted)
            or admitted!=sorted(set(admitted))):
        return False
    proof = _pairs(axes,mask,classes,admitted)
    for k,v in proof.items():
        if f[k]!=v or type(v) is list and not all(type(i) is int for i in f[k]):
            return False
    return (proof["policyWitness"] is None
            and f.get("evidenceTag")==digest({k:v for k,v in f.items() if k!="evidenceTag"}))


def verify(f,side,path):
    if f.get("comparison")=="present":
        return "match",None
    try:
        if _valid(f,side,path):
            return None,(f["model"],f["policyTag"],f["inputMask"],f["outputMask"],len(f["arguments"]))
    except (KeyError,TypeError,ValueError,RecursionError):
        pass
    return "unverified",None
