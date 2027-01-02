"""Check selected argument positions for equal values in the same observation."""
from itertools import combinations

from .arguments import _at
from .decision_errors import Exhausted, Unsupported
from .direct_calls import IndexLimit, Unresolved
from .event_order import _Unknown
from .integer_contract import domains_for, inspect_tuple, lower_tuple, visit_tuples
from .range_program import need
from .shape_schema import digest
from .structure import position


def bind(obj):
    from .contracts import _array, _int, _require, _shape
    from .range_links import options
    from .range_targets import validate
    _require(type(obj) is dict and obj.get("model")=="integers","expected integer arguments")
    extra = [k for k in ("helpers","callers","receiver") if k in obj]
    _shape(obj,"model","domains","arity","positions",*extra)
    options(obj)
    validate(obj)
    width = _int(obj["arity"],2,8)
    selected = [_int(i,0,width-1) for i in _array(obj["positions"],width)]
    _require(len(selected)>=2 and len(set(selected))==len(selected),"expected two or more distinct argument positions")
    return dict(obj,domains=domains_for(obj),positions=sorted(selected))


def unknown(reason):
    return dict(kind="argument-uniqueness",status="unsupported",comparison="unknown",complete=False,
                assumptions=[],reasons=[reason])


def _notes(policy):
    from .integer_contract import _notes as notes
    return notes(policy,per_row="compare selected positions within each reached call, count a colliding observation only once")


def _solve(policy,ev,lang):
    pairs = tuple(combinations(policy["positions"],2))
    counts = [0]*len(pairs)
    collisions,first = 0,None

    def visit(machine,inputs,values,route):
        nonlocal collisions,first
        collided = False
        for k,(a,b) in enumerate(pairs):
            machine.charge(0)
            if values[a]!=values[b]:
                continue
            counts[k] += 1
            collided = True
            if first is None:
                first = dict(inputs=list(inputs),positions=[a,b],value=values[a])
                if route is not None:
                    first["route"] = route
        collisions += int(collided)

    rows = visit_tuples(policy,ev,lang,visit,arity=policy["arity"])
    return dict(rows,comparison="present" if collisions else "absent",collisions=collisions,
                firstCollision=first,pairCounts=[dict(positions=list(p),count=n)
                                                 for p,n in zip(pairs,counts,strict=True)])


def describe(flow,file,node,unit,*,contract):
    try:
        lang = unit.lang
        ev = lower_tuple(flow,file,node,unit,contract)
        calls = inspect_tuple(ev,position(node),file,contract,lang,arity=contract["arity"])
        if "helpers" in contract:
            ev["calls"] = calls
        f = dict(kind="argument-uniqueness",status="solved",complete=True,reasons=[],policy=contract,
                 assumptions=_notes(contract),site=_at(file,node),**ev,**_solve(contract,ev,lang))
        f["evidenceTag"] = digest(f)
        return f
    except (Unsupported,Exhausted) as exc:
        return dict(unknown(str(exc)),status=exc.reason.value)
    except (IndexLimit,RecursionError):
        return dict(unknown("integer tuple limit exceeded"),status="exhausted")
    except (_Unknown,Unresolved):
        return unknown("unsupported integer arguments or declaration")


def check(f,side,path):
    from .review_inputs import _site
    from .range_targets import model
    if f.get("comparison")!="absent":
        return ("duplicate" if f.get("comparison")=="present" else "unknown"),None
    try:
        policy,at,lang = bind(f["policy"]),f["site"],side["language"]
        need(lang!="sql" and f["assumptions"]==_notes(policy) and _site(at) and at["file"]==path
             and at["byteOffset"]==side["byteOffset"] and at["line"]==side["line"]
             and ("calls" in f)==("helpers" in policy))
        site = dict(line=at["line"],byteOffset=at["byteOffset"])
        calls = inspect_tuple(f,site,path,policy,lang,arity=policy["arity"])
        need(digest(calls)==digest(f.get("calls",[])))
        expected = _solve(policy,f,lang)
        need(digest(expected)==digest({k:f[k] for k in expected}))
        need(f["evidenceTag"]==digest({k:v for k,v in f.items() if k!="evidenceTag"}))
        return None,model(policy,f)
    except (KeyError,ValueError,TypeError,IndexError,AttributeError,RecursionError):
        return "unverified",None
