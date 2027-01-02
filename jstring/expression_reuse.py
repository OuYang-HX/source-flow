"""Does a visible integer slot still hold the selected arithmetic expression?"""
from .argument_sources import _LANGUAGES
from .arguments import _at
from .decision_errors import Exhausted, Unsupported
from .direct_calls import Unresolved
from .event_order import _Unknown
from .range_program import need
from .shape_schema import digest
from .value_numbers import _OPS, Numbers, Syntax, limit

NOTES = ["integer inputs and locals, deterministic by-value operations, no hidden writes or conversions",
         "structural paths reaching this evaluation, no feasibility or overflow reasoning",
         "syntactic integer terms after copies, addition and multiplication may exchange direct operands"]


def bind(obj):
    from .contracts import _require
    _require(obj.keys()<={"model","property","helpers"} and obj.get("model")=="integers"
             and obj.get("helpers","snapshot")=="snapshot" and obj.get("property") in ("available","possible"),"expected an integer expression availability question")
    return dict(obj)


def _notes(contract):
    if "helpers" in contract:
        from .value_calls import NOTE
        return [*NOTES,NOTE]
    return list(NOTES)


def unknown(reason):
    return dict(kind="expression-reuse",status="unsupported",complete=False,reasons=[reason],
                comparison="unknown",assumptions=[],holders=[])


def _initial(f,model,path):
    from .review_observations import _point
    at = f["site"]["byteOffset"]
    slots = f["slots"]
    need(type(slots) is list and len(slots)<=64)
    env,visible = [],set()
    for k,row in enumerate(slots):
        site,scope = row["site"],row["scope"]
        need(_point(site,path) and _point(scope,path) and type(row["parameter"]) is bool
             and type(row["visible"]) is int and row["visible"]>=site["byteOffset"]["start"])
        if row["parameter"]:
            need(site["byteOffset"]["end"]<=at["start"])
            env.append((model.number(("input",k)),site))
        else:
            env.append(None)
        bounds = scope["byteOffset"]
        if row["visible"]<=at["start"] and bounds["start"]<=at["start"] and at["end"]<=bounds["end"]:
            visible.add(k)
    return env,visible


def solve(f,policy):
    from .review_observations import _point
    path,program,expr = f["site"]["file"],f["program"],f["selected"]
    linked = "helpers" in policy
    need(linked==("host" in f)==("calls" in f) and type(program) is list and 1<=len(program)<=255
         and type(expr) is list and (len(expr)==3 and expr[0] in _OPS or linked and len(expr)==2 and expr[0]=="call"))
    if linked:
        from .value_calls import LinkedNumbers
        model = LinkedNumbers(f["calls"],path)
    else:
        model = Numbers()
    initial,visible = _initial(f,model,path)
    todo = [(0,initial)]
    common,locations,visited = set(visible),{},set()
    paths = available = steps = 0
    while todo:
        pc,env = todo.pop()
        steps += 1
        limit(steps<=4096 and len(todo)<=64)
        if pc==len(program):
            if linked:
                model.evaluate(f["host"],env)
            key = model.evaluate(expr,env)
            held = {k for k in visible if env[k] and env[k][0]==key}
            common.intersection_update(held)
            for k in held:
                at = env[k][1]
                locations[k,at["byteOffset"]["start"]] = dict(slot=k,**at)
            paths += 1
            available += bool(held)
            limit(paths<=64 and len(locations)<=128)
            continue
        visited.add(pc)
        row = program[pc]
        targets = row["next"]
        need(type(targets) is list and all(k is None or type(k) is int and pc<k<=len(program) for k in targets))
        if row["kind"]=="branch":
            need(len(targets)==2 and any(k is not None for k in targets) and _point(row["at"],path)
                 and type(row["operands"]) is list and len(row["operands"])==2)
            for operand in row["operands"]:
                model.evaluate(operand,env)
            for dest in targets:
                if dest is not None:
                    todo.append((dest,env.copy()))
        else:
            need(row["kind"]=="writes" and len(targets)==1 and targets[0] is not None
                 and type(row["items"]) is list and len(row["items"])<=64)
            for write in row["items"]:
                index = write["slot"]
                need(type(index) is int and 0<=index<len(env) and _point(write["at"],path))
                env[index] = model.evaluate(write["value"],env),write["at"]
            todo.append((targets[0],env))
    need(paths and len(visited)==len(program),"incomplete availability graph")
    if linked:
        model.complete()
    coverage = "all" if available==paths else "partial" if available else "none"
    present = available==paths if policy["property"]=="available" else bool(available)
    return dict(comparison="present" if present else "absent",coverage=coverage,paths=paths,
                availablePaths=available,commonSlots=sorted(common),holders=[locations[k] for k in sorted(locations)],
                terms=len(model.terms))


def describe(flow,file,node,unit,*,contract):
    try:
        links = None
        if "helpers" in contract:
            from .value_calls import Links
            links = Links(flow,file,unit,contract)
        f = dict(kind="expression-reuse",status="solved",complete=True,reasons=[],policy=contract,
                 site=_at(file,node),assumptions=_notes(contract),**Syntax(unit,links).capture(unit,node))
        f.update(solve(f,contract))
        f["evidenceTag"] = digest(f)
        return f
    except (_Unknown,Unsupported,Unresolved) as exc:
        return unknown(str(exc) or "unconfirmed integer expression")
    except (Exhausted,RecursionError) as exc:
        return dict(unknown(str(exc) or "integer expression nesting limit exceeded"),status="exhausted")


def check(f,side,path):
    from .review_inputs import _site
    if f.get("comparison")=="present":
        return "reused",None
    try:
        policy,site = bind(f["policy"]),f["site"]
        need(side["language"] in _LANGUAGES and _site(site) and site["file"]==path
             and site["byteOffset"]==side["byteOffset"] and site["line"]==side["line"]
             and f["assumptions"]==_notes(policy) and f["evidenceTag"]==digest({k:v for k,v in f.items() if k!="evidenceTag"}))
        answer = solve(f,policy)
        need(answer["comparison"]=="absent" and digest(answer)==digest({k:f[k] for k in answer}))
        return None,(policy,f["selected"][0])
    except (KeyError,ValueError,TypeError,IndexError,AttributeError,RecursionError):
        return "unverified",None
