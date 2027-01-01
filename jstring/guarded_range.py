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
    _shape(obj,"selection","column" if sql else "argument",*limits)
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


def describe(flow,file,node,unit,*,contract):
    try:
        sql = contract["selection"]=="where"
        need(sql==(unit.lang=="sql"),"selected range model incompatible with language")
        if sql:
            plan = _filter(flow.ev,file,node,contract)
            result = _sql_result(plan,contract)
            evidence = dict(filter=plan)
        else:
            from .range_syntax import Lower
            lower = Lower(unit.node,unit.lang,node)
            program = lower.program()
            result = Machine(contract).solve(program)
            evidence = dict(parameter=lower.parameter,program=program)
        data = dict(kind="guarded-range",complete=True,status="solved",reasons=[],
                    assumptions=list(_SQL if sql else _NOTES),site=_at(file,node),
                    policy=contract,selection=contract["selection"],**result,**evidence)
        data["evidenceTag"] = digest(data)
        return data
    except (Unsupported,Exhausted) as issue:
        return dict(unknown(str(issue)),status=issue.reason.value)
    except (IndexLimit,RecursionError):
        return dict(unknown("range program limit exceeded"),status="exhausted")
    except (_Unknown,Unresolved):
        return unknown("unsupported integer procedure or branch")


def _program_sites(program,site,path):
    from .review_observations import _point
    stack = [program]
    charge = calls = 0
    while stack:
        code = stack.pop()
        need(type(code) is list)
        for step in code:
            charge += 1
            need(charge<=128 and type(step) is dict and _point(step["at"],path))
            if step["op"]=="if":
                stack.extend((step["then"],step["else"]))
            elif step["op"]=="observe":
                calls += 1
                need(step["at"]["byteOffset"]==site and step is code[-1])
                points = step["locations"]
                need(type(points) is list and len(points)==len(step["arguments"]))
                last = site["start"]
                for p in points:
                    need(_point(p,path) and last<p["byteOffset"]["start"]<p["byteOffset"]["end"]<site["end"])
                    last = p["byteOffset"]["end"]
            else:
                need(step["op"] in ("set","exit"))
    need(calls==1)


def check(f,side,path):
    from .review_inputs import _site
    from .review_observations import _point
    if f.get("comparison")!="absent":
        return ("range" if f.get("comparison")=="present" else "unknown"),None
    try:
        policy = bind(f["policy"])
        sql = policy["selection"]=="where"
        at = side["byteOffset"]
        need((side["language"]=="sql")==sql and f["assumptions"]==(_SQL if sql else _NOTES)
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
            _program_sites(f["program"],at,path)
            expected = Machine(policy).solve(f["program"])
        need(digest(expected)==digest({k:f[k] for k in expected}))
        need(f["evidenceTag"]==digest({k:v for k,v in f.items() if k!="evidenceTag"}))
        return None,policy
    except (KeyError,TypeError,ValueError,IndexError,AttributeError,RecursionError):
        return "unverified",None
