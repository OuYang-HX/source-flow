"""Which integer inputs can deliver a value outside the declared window?"""
from .arguments import _at
from .decision_errors import Exhausted, Unsupported
from .direct_calls import IndexLimit, Unresolved
from .event_order import _Unknown
from .range_program import LOW, HIGH, Machine, integer, need, summarize
from .shape_schema import digest

_NOTES = ["one ordinary signed integer parameter in the inclusive declared interval",
          "straight-line writes and structured ifs, no external mutation or preprocessing",
          "primitive arithmetic with all evaluated intermediate results in signed int32",
          "counts describe input values, not executions or distinct output values"]
_SQL = ["one non-null PostgreSQL int4 column over the declared inclusive interval",
        "ordinary built-in comparisons, only TRUE passes WHERE",
        "counts refer to key values, not physical rows"]


def bind(obj):
    from .contracts import _int, _require, _shape
    _require(type(obj) is dict and obj.get("selection") in ("argument","where"),
             "expected a call argument or a WHERE clause")
    sql = obj["selection"]=="where"
    limits = ("minParameter","maxParameter","minAllowed","maxAllowed")
    extra = ("helpers",) if not sql and "helpers" in obj else ()
    _shape(obj,"selection","column" if sql else "argument",*limits,*extra)
    if extra:
        _require(obj["helpers"]=="locals","expected local integer helpers")
    if sql:
        from .sql_key_ranges import valid_name
        _require(valid_name(obj["column"]),"expected a supported SQL column")
    else:
        _int(obj["argument"],0,15)
    for key in limits:
        _int(obj[key],LOW,HIGH)
    _require(obj["minParameter"]<=obj["maxParameter"] and obj["minAllowed"]<=obj["maxAllowed"],
             "invalid input or allowed interval")
    return dict(obj)


def unknown(reason):
    return dict(kind="guarded-range",complete=False,status="unsupported",assumptions=[],
                reasons=[reason],comparison="unknown")


def _filter(ev,file,node,contract):
    from .sql_key_ranges import describe,KeyRange
    request = KeyRange(file,node,contract["column"],contract["minParameter"],contract["maxParameter"],1,1<<32)
    result = describe(ev,file,node,contract=request)
    need(result["complete"],"unresolved SQL key filter")
    return {k:result[k] for k in ("ranges","falseRanges","unknownRanges","references")}


def _sql_result(plan,contract):
    coverage = []
    for key in ("ranges","falseRanges","unknownRanges"):
        items = plan[key]
        need(type(items) is list and len(items)<=130)
        previous = None
        for item in items:
            need(type(item) is list and len(item)==2)
            a,b = item
            need(integer(a) and integer(b) and a<=b and (previous is None or previous+1<a))
            previous = b
            coverage.append(item)
    next_key = contract["minParameter"]
    for a,b in sorted(coverage):
        need(a==next_key,"incomplete or overlapping SQL partition")
        next_key = b+1
    need(next_key==contract["maxParameter"]+1)
    return summarize([(a,b,(1,0)) for a,b in plan["ranges"]],contract)


def _assumptions(policy):
    notes = list(_SQL if policy["selection"]=="where" else _NOTES)
    if "helpers" in policy:
        notes.append("unique direct integer helpers in this snapshot, by-value local frames")
    return notes


def describe(flow,file,node,unit,*,contract):
    try:
        sql = contract["selection"]=="where"
        need(sql==(unit.lang=="sql"),"selected range model incompatible with language")
        if sql:
            plan = _filter(flow.ev,file,node,contract)
            result = _sql_result(plan,contract)
            evidence = dict(filter=plan)
        else:
            from .range_syntax import Expansion,Lower
            from .handle_syntax import module
            table = module(flow.ev,file,unit.lang,unit.node) if "helpers" in contract else None
            need(not table or unit.lang!="go" or "int" not in table,"shadowed Go integer type")
            lower = Lower(unit.node,unit.lang,node,expansion=Expansion(table))
            program = lower.program()
            result = Machine(contract).solve(program)
            evidence = dict(parameter=lower.parameter,program=program)
            if table is not None:
                evidence["calls"] = _program_sites(program,_at(file,node)["byteOffset"],file,True)
        data = dict(kind="guarded-range",complete=True,status="solved",reasons=[],
                    assumptions=_assumptions(contract),site=_at(file,node),
                    policy=contract,selection=contract["selection"],**result,**evidence)
        data["evidenceTag"] = digest(data)
        return data
    except (Unsupported,Exhausted) as issue:
        return dict(unknown(str(issue)),status=issue.reason.value)
    except (IndexLimit,RecursionError):
        return dict(unknown("range program limit exceeded"),status="exhausted")
    except (_Unknown,Unresolved):
        return unknown("unsupported integer procedure or branch")


def _preludes(test,depth=0):
    need(depth<=48 and type(test) is list and len(test) in (2,3))
    if test[0]=="with":
        need(len(test)==3 and type(test[1]) is list and test[1]
             and all(s["op"]=="invoke" for s in test[1]))
        yield test[1]
        yield from _preludes(test[2],depth+1)
    elif test[0] in ("and","or","not"):
        for part in test[1:]:
            yield from _preludes(part,depth+1)


def _program_sites(program,site,path,helpers):
    from .review_observations import _point
    invocations = []
    stack = [(program,())]
    charge = calls = 0
    while stack:
        code,parents = stack.pop()
        need(type(code) is list)
        for step in code:
            charge += 1
            need(charge<=128 and type(step) is dict and _point(step["at"],path))
            if step["op"]=="if":
                stack.extend([(step["else"],parents),(step["then"],parents)])
                stack.extend((p,parents) for p in _preludes(step["test"]))
            elif step["op"]=="invoke":
                target = step["target"]
                args = step["arguments"]
                need(helpers and len(invocations)<24 and len(parents)<6 and _point(target,path)
                     and target not in parents and type(args) is list and 1<=len(args)<=8)
                invocations.append(dict(site=step["at"],target=target,depth=len(parents)+1,arguments=len(args)))
                stack.append((step["body"],(*parents,target)))
            elif step["op"]=="return":
                need(parents and step is code[-1])
            elif step["op"]=="observe":
                need(not parents)
                calls += 1
                need(step["at"]["byteOffset"]==site and step is code[-1])
                points = step["locations"]
                need(type(points) is list and len(points)==len(step["arguments"]))
                last = site["start"]
                for p in points:
                    need(_point(p,path) and last<p["byteOffset"]["start"]<p["byteOffset"]["end"]<site["end"])
                    last = p["byteOffset"]["end"]
            else:
                need(step["op"]=="set" or not parents and step["op"]=="exit" and step is code[-1])
    need(calls==1)
    return invocations


def check(f,side,path):
    from .review_inputs import _site
    from .review_observations import _point
    if f.get("comparison")!="absent":
        return ("range" if f.get("comparison")=="present" else "unknown"),None
    try:
        policy = bind(f["policy"])
        sql = policy["selection"]=="where"
        at = side["byteOffset"]
        need((side["language"]=="sql")==sql and f["assumptions"]==_assumptions(policy)
             and ("calls" in f)==("helpers" in policy)
             and policy["selection"]==f["selection"] and _site(f["site"])
             and f["site"]["file"]==path and f["site"]["byteOffset"]==at)
        if sql:
            refs = f["filter"]["references"]
            need(type(refs) is list and 1<=len(refs)<=64 and "program" not in f and "parameter" not in f)
            need(all(_point(p,path) and at["start"]<p["byteOffset"]["start"]
                     and p["byteOffset"]["end"]<=at["end"] for p in refs))
            expected = _sql_result(f["filter"],policy)
        else:
            need(_point(f["parameter"],path) and f["parameter"]["byteOffset"]["end"]<=at["start"]
                 and "filter" not in f)
            calls = _program_sites(f["program"],at,path,"helpers" in policy)
            need(digest(calls)==digest(f.get("calls",[])))
            expected = Machine(policy).solve(f["program"])
        need(digest(expected)==digest({k:f[k] for k in expected}))
        need(f["evidenceTag"]==digest({k:v for k,v in f.items() if k!="evidenceTag"}))
        return None,policy
    except (KeyError,TypeError,ValueError,IndexError,AttributeError,RecursionError):
        return "unverified",None
