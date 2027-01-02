"""Check joint linear obligations on the arguments of each reached call."""
from itertools import product
from math import prod

from .arguments import _at
from .decision_errors import Exhausted, Unsupported
from .direct_calls import IndexLimit, Unresolved
from .event_order import _Unknown
from .guarded_range import _program_sites
from .loops import _COMPARE
from .range_program import HIGH, LOW, Machine, limit, need
from .shape_schema import digest
from .structure import position


def domains_for(obj):
    from .contracts import _array, _int, _require
    domains = []
    for pair in _array(obj["domains"],4):
        _require(len(_array(pair,2))==2,"expected a pair of integer bounds")
        lo,hi = (_int(n,LOW,HIGH) for n in pair)
        _require(lo<=hi,"empty entry interval")
        domains.append([lo,hi])
    _require(domains,"at least one input domain is required")
    return domains


def bind(obj):
    from .contracts import _array, _int, _require, _shape
    from .range_links import options
    _require(type(obj) is dict,"expected an integer contract")
    from .range_targets import validate
    validate(obj)
    extra = [k for k in ("helpers","callers","receiver") if k in obj]
    _shape(obj,"domains","constraints",*extra)
    options(obj)
    domains,checks = domains_for(obj),[]
    width = None
    for row in _array(obj["constraints"],8):
        _require(type(row) is dict,"expected a joint constraint")
        uses = "parameters" in row
        _shape(row,"arguments","operator","constant",*(["parameters"] if uses else []))
        op = row["operator"]
        _require(type(op) is str and op in _COMPARE,"unknown comparison")
        args = [_int(v,LOW,HIGH) for v in _array(row["arguments"],8)]
        _require(any(args) and (width is None or width==len(args)),"expected consistent argument weights")
        width = len(args)
        guard = dict(arguments=args,operator=op,constant=_int(row["constant"],LOW,HIGH))
        if uses:
            weights = [_int(v,LOW,HIGH) for v in _array(row["parameters"],4)]
            _require(len(weights)==len(domains),"expected one weight per input domain")
            guard["parameters"] = weights
        checks.append(guard)
    _require(checks,"at least one argument constraint is required")
    return dict(obj,domains=domains,constraints=checks)


def unknown(reason):
    return dict(kind="integer-contract",complete=False,status="unsupported",comparison="unknown",
                reasons=[reason],assumptions=[])


def _notes(policy,*,per_row="one violation per reached tuple even when more than one constraint fails"):
    result = ["independent signed integers in inclusive input intervals, last parameter varies fastest",
              "by-value scalar arguments, no external mutations or preprocessing effects",
              "signed int32 for source operations, mathematical integer arithmetic for contract checks",
              per_row]
    if "callers" in policy:
        result.append("only direct supplied caller paths, one observation per path and input tuple")
    if "helpers" in policy:
        result.append("only resolved integer helpers with no extra initialization or dispatch effects")
    if "receiver" in policy:
        from .range_targets import NOTE
        result.append(NOTE)
    return result


def size(policy):
    return prod(b-a+1 for a,b in policy["domains"])


class Tuples(Machine):
    def __init__(self,policy,lang,*,arity=None):
        super().__init__(dict(policy,selection="tuple",argument=0,arithmetic="finite"),lang)
        limit(size(policy)<=256)
        self.grid = list(product(*(range(a,b+1) for a,b in policy["domains"])))
        self.width = arity if arity is not None else len(policy["constraints"][0]["arguments"])

    def inputs(self):
        return [(i,i,tuple((0,x) for x in row)+(None,)*(32-len(row))) for i,row in enumerate(self.grid)]

    def observation(self,values,index,arrival):
        if self.next_arity is not None:
            return super().observation(values,index,arrival)
        need(not arrival and len(values)==self.width and all(m==0 for m,_ in values),
             "unexpected call argument tuple")
        return [b for _,b in values]


def _test(test,args,inputs):
    value = sum(a*b for a,b in zip(test["arguments"],args,strict=True))
    if "parameters" in test:
        value += sum(a*b for a,b in zip(test["parameters"],inputs,strict=True))
    return _COMPARE[test["operator"]](value,test["constant"])


def visit_tuples(policy,ev,lang,visit,*,arity=None):
    """Preserve input and route correlation for every observation of a tuple."""
    machine = Tuples(policy,lang,arity=arity)
    routed = "routes" in ev
    pieces,counts = [],[]
    for i,frames in enumerate(ev.get("routes",[()])):
        reached = 0
        for low,high,values in machine.parts(ev["program"],frames):
            need(0<=low<=high<len(machine.grid))
            pieces.append([i,low,high,values] if routed else [low,high,values])
            limit(len(pieces)<=512)
            reached += high-low+1
            for index in range(low,high+1):
                visit(machine,machine.grid[index],values,i if routed else None)
        counts.append(reached)
    total = len(counts)*len(machine.grid)
    reached = sum(counts)
    need(reached,"no input tuple reaches this observation")
    extra = dict(reachedByRoute=counts) if routed else {}
    return dict(total=total,reached=reached,notReached=total-reached,pieces=pieces,**extra)


def _solve(policy,ev,lang):
    constraints = policy["constraints"]
    failures = [0]*len(constraints)
    first = None
    violations = 0

    def visit(machine,inputs,values,route):
        nonlocal first,violations
        failed = []
        for k,test in enumerate(constraints):
            machine.charge(0)
            if not _test(test,values,inputs):
                failures[k] += 1
                failed.append(k)
        if failed:
            violations += 1
            if first is None:
                first = dict(inputs=list(inputs),arguments=list(values),constraints=failed)
                if route is not None:
                    first["route"] = route

    return dict(visit_tuples(policy,ev,lang,visit),
                violations=violations,failedByConstraint=failures,firstViolation=first,
                comparison="present" if violations else "absent")


def inspect_tuple(ev,site,path,policy,lang,*,arity=None,capture=None):
    from .range_callers import _frame, inspect
    need(("routes" in ev)==("callers" in policy))
    if arity is None:
        arity = len(policy["constraints"][0]["arguments"])
    from .range_targets import verify
    receiver = verify(ev,site,path,policy,lang)
    calls = _program_sites(ev["program"],site["byteOffset"],path,policy.get("helpers"),
                           expected_arity=arity,capture=capture,receiver=receiver)
    if "routes" in ev:
        calls.extend(inspect(ev,path,policy,site,_program_sites))
    else:
        need(_frame(ev,site,path)==len(policy["domains"]),"input count does not match the entry")
    return calls


def lower_tuple(flow,file,node,unit,contract):
    from .range_callers import lower_routes
    from .range_links import declarations
    from .range_syntax import Lower
    lang = unit.lang
    need(lang!="sql","expected a direct procedure call")
    limit(size(contract)<=256)
    table,shared = declarations(flow.ev,file,lang,unit.node,dict(contract,arithmetic="finite"))
    lower = Lower(unit.node,lang,node,expansion=shared,inner=True,receiver=contract.get("receiver"))
    evidence = dict(owner=position(unit.node),parameters=lower.formals,program=lower.program(),**lower.observed)
    if "callers" in contract:
        evidence["routes"] = lower_routes(unit.node,lang,table,shared,lower.arity,
                                           root_arity=len(contract["domains"]))
    return evidence


def describe(flow,file,node,unit,*,contract):
    try:
        lang = unit.lang
        evidence = lower_tuple(flow,file,node,unit,contract)
        calls = inspect_tuple(evidence,position(node),file,contract,lang)
        if "helpers" in contract:
            evidence["calls"] = calls
        data = dict(kind="integer-contract",complete=True,status="solved",reasons=[],policy=contract,
                    assumptions=_notes(contract),site=_at(file,node),**evidence,**_solve(contract,evidence,lang))
        data["evidenceTag"] = digest(data)
        return data
    except (Unsupported,Exhausted) as issue:
        return dict(unknown(str(issue)),status=issue.reason.value)
    except (IndexLimit,RecursionError):
        return dict(unknown("integer tuple limit exceeded"),status="exhausted")
    except (_Unknown,Unresolved):
        return unknown("unsupported integer arguments or declaration")


def check(f,side,path,*,change=False):
    from .review_inputs import _site
    if f.get("comparison")!="absent" and not (change and f.get("comparison")=="present"):
        return ("violation" if f.get("comparison")=="present" else "unknown"),None
    try:
        policy = bind(f["policy"])
        at = f["site"]
        need(side["language"]!="sql" and f["assumptions"]==_notes(policy)
             and ("calls" in f)==("helpers" in policy) and _site(at)
             and at["file"]==path and at["byteOffset"]==side["byteOffset"])
        calls = inspect_tuple(f,dict(line=at["line"],byteOffset=at["byteOffset"]),path,policy,side["language"])
        need(digest(calls)==digest(f.get("calls",[])))
        expected = _solve(policy,f,side["language"])
        need(digest(expected)==digest({k:f[k] for k in expected}))
        need(f["evidenceTag"]==digest({k:v for k,v in f.items() if k!="evidenceTag"}))
        from .range_targets import model
        return None,model(policy,f)
    except (KeyError,ValueError,TypeError,IndexError,AttributeError,RecursionError):
        return "unverified",None
