"""Truth partitions at one reached branch or a non-null integer WHERE."""
from .arguments import _at
from .decision_errors import Exhausted, Unsupported
from .direct_calls import IndexLimit, Unresolved
from .event_order import _Unknown
from .guarded_range import _assumptions, _check_partition, _filter, _program_sites
from .range_program import LOW, HIGH, Machine, limit, need
from .shape_schema import digest
from .structure import position


def bind(obj):
    from .contracts import _int, _require, _shape
    _require(type(obj) is dict and obj.get("property") in ("always-true","always-false","can-fail","unreachable","differs"),
             "choose always-true, always-false, can-fail, unreachable or differs")
    sql = "column" in obj
    _require(not sql or obj["property"] in ("always-true","always-false","differs"),"expected a SQL truth property")
    extra = ["column"] if sql else [k for k in ("helpers","callers") if k in obj]
    arithmetic = ["arithmetic"] if not sql and "arithmetic" in obj else []
    expected = ["operator","threshold"] if obj["property"]=="differs" else []
    if "basis" in obj:
        _require(expected and not sql and obj["basis"]=="return" and "helpers" in obj,
                 "the return comparison needs differs and explicit helper resolution")
        extra.append("basis")
    _shape(obj,"property","minParameter","maxParameter",*extra,*arithmetic,*expected)
    if expected:
        _require(obj["operator"] in ("<","<=",">",">=","==","!="),"expected an integer comparison")
        _int(obj["threshold"],LOW,HIGH)
    _require(not arithmetic or obj["arithmetic"]=="finite","expected finite integer arithmetic")
    _int(obj["minParameter"],LOW,HIGH)
    _int(obj["maxParameter"],LOW,HIGH)
    _require(obj["minParameter"]<=obj["maxParameter"],"empty condition input domain")
    if sql:
        from .sql_key_ranges import valid_name
        _require(valid_name(obj["column"]),"expected a supported SQL column")
    else:
        from .range_links import options
        options(obj)
    return dict(obj)


def unknown(reason):
    return dict(kind="condition-state",complete=False,status="unsupported",assumptions=[],
                reasons=[reason],comparison="unknown")


def _notes(policy,evidence=None):
    reference = (["expected comparison of the initial input to the declared threshold, at reached inputs only"]
                 if policy["property"]=="differs" else [])
    if "basis" in policy:
        reference = ["the declared predicate is applied to the resolved helper result on the same execution"]
    if "column" in policy:
        return ["one non-null PostgreSQL int4 column over the declared inclusive interval",
                "SQL UNKNOWN is a truth value distinct from TRUE and FALSE",
                "counts refer to key values, not physical rows"]+reference
    notes = _assumptions(dict(policy,selection="condition"),evidence=evidence)+[
        "only integer inputs reaching the selected condition contribute to its truth counts"]
    if policy["property"]=="unreachable":
        notes[-1] = "counts concern arrival at this direct call within the declared input domain only"
    if policy["property"]=="can-fail":
        notes.append("standard assertion enabled, false means local failure, no consequence inferred")
    return notes+reference


def _difference(policy,parts):
    """Intersect actual truth segments with the expected input cut, even on very wide domains."""
    from .loop_intervals import _partition
    from .loops import _COMPARE
    compare,threshold = _COMPARE[policy["operator"]],policy["threshold"]
    count = 0
    first = None
    for *route,low,high,value in parts:
        for a,b in _partition(low,high,[(1,-threshold)]):
            expected = "true" if compare(a,threshold) else "false"
            if value==expected:
                continue
            count += b-a+1
            if first is None:
                first = dict(input=a,expected=expected,actual=value)
                if route:
                    first["route"] = route[0]
    return dict(mismatches=count,firstMismatch=first)


def _collect(policy,groups,*,differences=None):
    counts = dict(true=0,false=0,unknown=0)
    first = dict.fromkeys(counts)
    parts,by_route = [],[]
    for index,group in enumerate(groups):
        n = 0
        for low,high,value in group:
            size = high-low+1
            counts[value] += size
            n += size
            if first[value] is None:
                first[value] = dict(input=low)
                if "callers" in policy:
                    first[value]["route"] = index
            parts.append([index,low,high,value] if "callers" in policy else [low,high,value])
            limit(len(parts)<=512)
        by_route.append(n)
    reached = sum(by_route)
    need(reached,"no input reaches the selected condition")
    prop = policy["property"]
    extra = dict(reachedByRoute=by_route) if "callers" in policy else {}
    if prop=="differs":
        extra.update(_difference(policy,parts) if differences is None else differences)
        matched = extra["mismatches"]>0
    else:
        matched = counts["false"]>0 if prop=="can-fail" else counts[prop.removeprefix("always-")]==reached
    return dict(property=prop,comparison="present" if matched else "absent",pieces=parts,
                reached=reached,trueCount=counts["true"],falseCount=counts["false"],
                unknownCount=counts["unknown"],firstTrue=first["true"],firstFalse=first["false"],
                firstUnknown=first["unknown"],**extra)


def _solve(policy,evidence,lang):
    result = _evaluate(policy,evidence,lang)
    if policy.get("callers")=="snapshot":
        from .range_callers import publish
        publish(result,evidence["routes"],policy)
    return result


def _evaluate(policy,evidence,lang):
    if "basis" in policy:
        from .return_condition import evaluate
        return evaluate(policy,evidence,lang,_collect)
    if policy["property"]=="unreachable":
        from .range_arrival import solve
        return solve(policy,evidence,lang)
    if "column" in policy:
        plan = evidence["filter"]
        _check_partition(plan,policy)
        groups = [sorted((a,b,truth) for k,truth in (("ranges","true"),("falseRanges","false"),
                          ("unknownRanges","unknown")) for a,b in plan[k])]
    else:
        machine = Machine(dict(policy,selection="condition",argument=0),lang)
        groups = []
        for route in evidence.get("routes",[()]):
            parts = machine.parts(evidence["program"],route)
            groups.append([(a,b,"true" if form==(0,1) else "false") for a,b,form in parts])
    return _collect(policy,groups)


def _inspect(ev,site,path,policy):
    from .review_observations import _point
    target = site["byteOffset"]
    need(("routes" in ev)==("callers" in policy))
    if "column" in policy:
        need("program" not in ev and "calls" not in ev)
        refs = ev["filter"]["references"]
        need(type(refs) is list and 1<=len(refs)<=64)
        need(all(_point(p,path) and target["start"]<p["byteOffset"]["start"]
                 and p["byteOffset"]["end"]<=target["end"] for p in refs))
        return []
    need("filter" not in ev)
    if policy["property"]=="unreachable":
        need("testSite" not in ev)
        calls = _program_sites(ev["program"],target,path,policy.get("helpers"),context="arrival")
    else:
        need(_point(ev["testSite"],path))
        calls = _program_sites(ev["program"],target,path,policy.get("helpers"),
                               capture=(0,ev["testSite"]),context="condition")
    if "callers" in policy:
        from . import range_callers
        need("parameter" not in ev)
        calls.extend(range_callers.inspect(ev,path,policy,site,_program_sites))
    else:
        need(_point(ev["parameter"],path) and ev["parameter"]["byteOffset"]["end"]<=target["start"])
    return calls


def _lower(flow,file,node,unit,policy):
    from .range_links import declarations
    from .range_syntax import Lower
    lang = unit.lang
    assertion = policy["property"]=="can-fail"
    callers,helpers = "callers" in policy,"helpers" in policy
    table,shared = declarations(flow.ev,file,lang,unit.node,policy,
                                index=assertion and lang in ("c","cpp","rust"))
    arrival = policy["property"]=="unreachable"
    if arrival:
        guard = None
    elif assertion:
        from .condition_assertions import condition
        guard = condition(node,unit,table)
    else:
        need(node.type==("if_expression" if lang=="rust" else "if_statement")
             and not node.has_error and not node.child_by_field_name("initializer"),
             "select a complete ordinary if without an initializer")
        guard = node.child_by_field_name("condition")
        need(guard,"missing comparison")
    lower = Lower(unit.node,lang,node,expansion=shared,inner=callers,focus=guard,
                  context="arrival" if arrival else "condition")
    ev = dict(program=lower.program())
    if not arrival:
        ev["testSite"] = position(guard)
    if callers:
        from .range_callers import lower_routes
        ev.update(owner=position(unit.node),parameters=lower.formals,
                  routes=lower_routes(unit.node,lang,table,shared,lower.arity))
    else:
        ev["parameter"] = lower.parameter
    calls = _inspect(ev,position(node),file,policy)
    if helpers:
        ev["calls"] = calls
    return ev


def describe(flow,file,node,unit,*,contract):
    try:
        sql = "column" in contract
        need(sql==(unit.lang=="sql"),"condition options incompatible with language")
        evidence = (dict(filter=_filter(flow.ev,file,node,contract)) if sql else
                    _lower(flow,file,node,unit,contract))
        data = dict(kind="condition-state",complete=True,status="solved",reasons=[],
                    assumptions=_notes(contract,evidence),site=_at(file,node),policy=contract,
                    **evidence,**_solve(contract,evidence,unit.lang))
        data["evidenceTag"] = digest(data)
        return data
    except (Unsupported,Exhausted) as issue:
        return dict(unknown(str(issue)),status=issue.reason.value)
    except (IndexLimit,RecursionError):
        return dict(unknown("condition program limit exceeded"),status="exhausted")
    except (_Unknown,Unresolved):
        return unknown("unsupported condition or procedure")


def check(f,side,path,*,change=False):
    from .review_inputs import _site
    if f.get("comparison")!="absent" and not (change and f.get("comparison")=="present"):
        reason = ("unreachable" if f.get("property")=="unreachable" else
                  "failure" if f.get("property")=="can-fail" else
                  "mismatch" if f.get("property")=="differs" else "constant")
        return (reason if f.get("comparison")=="present" else "unknown"),None
    try:
        policy = bind(f["policy"])
        at = f["site"]
        need(policy["property"]!="can-fail" or side["language"] in ("java","python","rust","c","cpp"))
        need(("column" in policy)==(side["language"]=="sql") and f["assumptions"]==_notes(policy,f)
             and ("calls" in f)==("helpers" in policy) and _site(at) and at["file"]==path
             and at["byteOffset"]==side["byteOffset"])
        calls = _inspect(f,dict(line=at["line"],byteOffset=at["byteOffset"]),path,policy)
        need(digest(calls)==digest(f.get("calls",[])))
        expected = _solve(policy,f,side["language"])
        need(digest(expected)==digest({k:f[k] for k in expected}))
        need(f["evidenceTag"]==digest({k:v for k,v in f.items() if k!="evidenceTag"}))
        return None,policy
    except (KeyError,TypeError,ValueError,IndexError,AttributeError,RecursionError):
        return "unverified",None
