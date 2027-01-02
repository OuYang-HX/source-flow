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
    _require(type(obj) is dict and obj.get("selection") in
             ("argument","capture","value","element","divisor","formula","where"),
             "expected a call, value, element, divisor, formula or WHERE clause")
    mode = obj["selection"]
    sql = mode=="where" or mode in ("value","formula","divisor") and "column" in obj
    limits = ("minParameter","maxParameter")
    if mode=="formula":
        limits += ("scale","offset")
    elif mode not in ("element","divisor"):
        limits += ("minAllowed","maxAllowed")
    extra = [key for key in ("helpers","callers") if not sql and key in obj]
    fields = ["column"] if sql else ["argument"] if mode=="argument" else []
    if "arithmetic" in obj:
        _require(mode!="where" and obj["arithmetic"]=="finite","expected finite integer arithmetic")
        fields.append("arithmetic")
    if "receiver" in obj:
        from .range_targets import validate
        _require(mode in ("argument","capture") and "observer" not in obj,
                 "qualified receivers require a single call or its argument")
        validate(obj)
        fields.append("receiver")
    if "observer" in obj:
        import re
        marker = obj["observer"]
        _require(mode in ("argument","capture") and obj.get("arithmetic")=="finite" and
                 "callers" not in obj and type(marker) is str and re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]{0,63}",marker),
                 "expected a named direct observer in one finite procedure")
        fields.append("observer")
    _shape(obj,"selection",*fields,*limits,*extra)
    from .range_links import options
    options(obj)
    if sql:
        from .sql_key_ranges import valid_name
        _require(valid_name(obj["column"]),"expected a supported SQL column")
    elif obj["selection"]=="argument":
        _int(obj["argument"],0,15)
    for key in limits:
        _int(obj[key],LOW,HIGH)
    _require(obj["minParameter"]<=obj["maxParameter"] and obj.get("minAllowed",0)<=obj.get("maxAllowed",0),
             "invalid input or allowed interval")
    if mode=="formula":
        _require(all(integer(obj["scale"]*obj[k]+obj["offset"]) for k in ("minParameter","maxParameter")),
                 "expected formula exceeds signed int32")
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


def _check_partition(plan,contract):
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


def _sql_result(plan,contract):
    _check_partition(plan,contract)
    return summarize([(a,b,(1,0)) for a,b in plan["ranges"]],contract)


_SWITCH_NOTE = "local scalar writes and structured branches, no external mutation or preprocessing"


def _includes_switch(evidence):
    """Look only at the selected program and its caller frames, including helper preludes."""
    if not evidence or "program" not in evidence:
        return False
    pending = [evidence["program"],evidence.get("routes",[])]
    budget = 32768
    while pending:
        value = pending.pop()
        if type(value) is dict:
            if value.get("op")=="switch":
                return True
            values = (value[k] for k in ("program","body","then","else","test","arguments") if k in value)
        elif type(value) is list:
            values = value
        else:
            continue
        for child in values:
            budget -= 1
            need(budget>=0,"malformed integer evidence")
            if type(child) in (list,dict):
                pending.append(child)
    return False


def comparison_notes(f):
    # The verifier has checked the exact note for each side. A switch and
    # an equivalent if chain share the same signed arithmetic contract.
    return [_SWITCH_NOTE if note==_NOTES[1] else note for note in f["assumptions"]]


def _assumptions(policy,*,filtered=False,evidence=None):
    notes = list(_SQL if policy["selection"]=="where" else _NOTES)
    if _includes_switch(evidence):
        notes[1] = _SWITCH_NOTE
    if "callers" in policy:
        notes[0] = "one signed integer parameter per local root in the inclusive declared interval"
        notes[-1] = "counts describe local path and input pairs, not distinct outputs or executions"
        if policy["callers"]=="snapshot":
            notes[0] = "one signed integer per snapshot root, or one invocation of a parameterless entry"
            notes[-1] = "counts describe path and input pairs in the explicitly supplied sources"
            notes.append("only resolved direct procedures in the chosen module scope, no external entries")
        else:
            notes.append("only direct calls in the supplied file, no claim about other callers")
    if policy.get("helpers")=="snapshot":
        notes.append("explicit snapshot declarations, direct by-value helpers without initialization effects")
    elif "helpers" in policy:
        notes.append("unique direct integer helpers in this snapshot, by-value local frames")
    if "column" in policy and policy["selection"]!="where":
        notes[0] = _SQL[0]
        notes[1] = "one single-table PostgreSQL projection with ordinary arithmetic"
        if filtered or policy["selection"]!="formula":
            notes[3] = "one observation per admitted key, only TRUE passes the optional WHERE"
    if policy["selection"]=="formula":
        notes.append("expected scale times the input plus offset at every reached input")
    if policy["selection"]=="element":
        notes.append("zero-based index before any Rust usize conversion, not runtime failure semantics")
    if policy["selection"]=="divisor":
        notes.append("zero right operand only, no evaluation of division or remainder")
    if "observer" in policy:
        notes[1] = "structured bounded loops and local integer writes, no external mutation or preprocessing"
        notes[3] = "reached counts initial inputs, below and above count ordered visits"
        notes.append("the selected observer is assumed to return normally without effects")
    if "arithmetic" in policy:
        notes.append("all declared integers checked individually, no fractional or signed-zero distinction")
    if "receiver" in policy:
        from .range_targets import NOTE
        notes.append(NOTE)
    return notes


def describe(flow,file,node,unit,*,contract):
    try:
        sql = "column" in contract
        formula = contract["selection"]=="formula"
        need(sql==(unit.lang=="sql"),"selected range model incompatible with language")
        if sql and contract["selection"]!="where":
            from . import range_formula
            evidence = range_formula.project(flow.ev,file,node,contract)
            result = range_formula.solve(evidence,contract)
        elif sql:
            plan = _filter(flow.ev,file,node,contract)
            result = _sql_result(plan,contract)
            evidence = dict(filter=plan)
        else:
            from .range_syntax import Lower
            from .range_links import declarations
            from .structure import position
            upward,helpers = "callers" in contract,contract.get("helpers")
            table,shared = declarations(flow.ev,file,unit.lang,unit.node,contract)
            from .range_locations import locate
            expr = node
            if formula and node.type in ("return_statement","return_expression"):
                from .ticket_returns import _return_expression
                expr = _return_expression(node,unit.lang)
            call,execution,selected = locate(expr,unit.lang,contract)
            if formula:
                from . import range_formula
                execution = range_formula.execution(execution)
                if expr!=node:
                    need(selected.get("context")=="return")
                    selected["expressionSite"] = position(expr)
            context = selected.get("context")
            lower = Lower(unit.node,unit.lang,call,expansion=shared,inner=upward,
                          focus=expr if context else None,context=context,observer=contract.get("observer"),
                          receiver=contract.get("receiver"))
            if contract["selection"]=="element":
                from . import range_elements
                execution,info = range_elements.bind(lower,node,execution)
                selected.update(info)
            elif contract["selection"]=="divisor":
                from . import range_divisors
                execution,info = range_divisors.bind(lower,node,execution)
                selected.update(info)
            program = lower.program()
            from .range_targets import verify
            selected.update(lower.observed)
            receiver = verify(selected,position(call),file,contract,unit.lang)
            calls = _program_sites(program,position(call)["byteOffset"],file,helpers,context=context,
                                   observer=contract.get("observer"),receiver=receiver) if helpers or receiver else []
            if upward:
                from . import range_callers
                routes = range_callers.lower_routes(unit.node,unit.lang,table,shared,lower.arity)
                evidence = dict(owner=position(unit.node),parameters=lower.formals,program=program,routes=routes)
                calls.extend(range_callers.inspect(evidence,file,contract,position(call),_program_sites))
                result = range_callers.solve(program,routes,execution,unit.lang)
            else:
                result = Machine(execution,unit.lang).solve(program)
                evidence = dict(parameter=lower.parameter,program=program)
            if contract["selection"]=="divisor":
                result = range_divisors.classify(result)
            if formula:
                result = range_formula.classify(result,contract)
            if contract.get("callers")=="snapshot":
                range_callers.publish(result,routes,contract)
            evidence.update(selected)
            if helpers:
                evidence["calls"] = calls
        data = dict(kind="guarded-range",complete=True,status="solved",reasons=[],
                    assumptions=_assumptions(contract,filtered="whereSite" in evidence,evidence=evidence),site=_at(file,node),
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


def _program_sites(program,site,path,helpers,expected_arity=None,capture=None,context=None,observer=None,receiver=None):
    from .review_observations import _point
    invocations = []
    stack = [(program,(),0,False)]
    charge = calls = 0
    while stack:
        code,parents,nesting,in_switch = stack.pop()
        source = parents[-1][0] if parents else path
        need(type(code) is list)
        for step in code:
            charge += 1
            need(charge<=128 and type(step) is dict and _point(step["at"],source))
            if parents and helpers=="snapshot":
                from .range_callers import _inside
                need(_inside(parents[-1][1],step["at"]))
            if step["op"] in ("if","while"):
                if step["op"]=="while":
                    need(nesting<4)
                    stack.append((step["body"],parents,nesting+1,in_switch))
                    if "post" in step:
                        need(type(step["post"]) is dict and step["post"]["op"]=="set")
                        stack.append(([step["post"]],parents,nesting+1,in_switch))
                else:
                    stack.extend([(step["else"],parents,nesting,in_switch),(step["then"],parents,nesting,in_switch)])
                stack.extend((p,parents,nesting,in_switch) for p in _preludes(step["test"]))
            elif step["op"]=="switch":
                from .switch_program import inspect
                inspect(step,source)
                stack.extend((arm["body"],parents,nesting,True) for arm in step["arms"])
            elif step["op"] in ("break","continue"):
                need((nesting or in_switch and step["op"]=="break") and step is code[-1])
            elif step["op"]=="invoke":
                target = step["target"]
                args = step["arguments"]
                from .range_links import edge
                destination,files = edge(step,helpers,source)
                frame = (destination,target)
                need(helpers and len(invocations)<24 and len(parents)<6 and _point(target,destination)
                     and frame not in parents and type(args) is list and 1<=len(args)<=8)
                invocations.append(dict(site=step["at"],target=target,depth=len(parents)+1,
                                        arguments=len(args),**files))
                stack.append((step["body"],(*parents,frame),0,False))
            elif step["op"]=="return":
                need(parents and step is code[-1])
            elif step["op"] in ("observe","visit"):
                need(not parents and step["at"]["byteOffset"]==site)
                if observer is None:
                    need(step["op"]=="observe" and not nesting and step is code[-1] and "observer" not in step)
                else:
                    need(step["op"]=="visit" and nesting and step["observer"]==observer and context is None)
                calls += 1
                if "host" in step:
                    host = step["host"]
                    need(context is None and observer is None and _point(host["at"],path)
                         and host["kind"] in ("local","return","tail"))
                    outer = host["at"]["byteOffset"]
                    if host["kind"]=="tail":
                        need(outer==site)
                    else:
                        need(outer["start"]<site["start"] and site["end"]<=outer["end"])
                need(("receiverKey" in step)==(receiver is not None))
                if receiver:
                    need(step["receiverKey"]==receiver["identity"])
                points = step["locations"]
                need(type(points) is list and len(points)==len(step["arguments"]))
                need(expected_arity is None or len(points)==expected_arity)
                if capture is not None:
                    index,selected = capture
                    need(type(index) is int and 0<=index<len(points) and points[index]==selected)
                need(step.get("context")==context)
                if context and context!="arrival":
                    need(len(points)==1 and _point(points[0],path))
                    span = points[0]["byteOffset"]
                    if context=="condition":
                        test = step["arguments"][0]
                        need(type(test) is list and len(test)==2 and test[0]=="truth")
                        stack.extend((p,parents,nesting,in_switch) for p in _preludes(test[1]))
                    if context=="tail":
                        need(span==site)
                    else:
                        need(site["start"]<span["start"]<span["end"]<=site["end"])
                    continue
                last = receiver["member"]["byteOffset"]["end"] if receiver else site["start"]
                for p in points:
                    need(_point(p,path) and last<p["byteOffset"]["start"]<p["byteOffset"]["end"]<site["end"])
                    last = p["byteOffset"]["end"]
            else:
                need(step["op"]=="set" or not parents and step["op"]=="exit" and
                     (step is code[-1] or context=="arrival"))
    need(calls==1)
    return invocations


def check(f,side,path,*,change=False):
    from .review_inputs import _site
    from .review_observations import _point
    if f.get("comparison")!="absent" and not (change and f.get("comparison")=="present"):
        return ("range" if f.get("comparison")=="present" else "unknown"),None
    try:
        policy = bind(f["policy"])
        sql = "column" in policy
        formula = policy["selection"]=="formula"
        at = side["byteOffset"]
        notes = _assumptions(policy,filtered="whereSite" in f,evidence=f)
        need((side["language"]=="sql")==sql and f["assumptions"]==notes
             and ("calls" in f)==("helpers" in policy) and ("routes" in f)==("callers" in policy)
             and policy["selection"]==f["selection"] and _site(f["site"])
             and f["site"]["file"]==path and f["site"]["byteOffset"]==at)
        if sql and policy["selection"]!="where":
            from . import range_formula
            expected = range_formula.verify_projection(f,path,at,policy)
        elif sql:
            refs = f["filter"]["references"]
            need(type(refs) is list and 1<=len(refs)<=64 and "program" not in f and "parameter" not in f)
            need(all(_point(p,path) and at["start"]<p["byteOffset"]["start"]
                     and p["byteOffset"]["end"]<=at["end"] for p in refs))
            expected = _sql_result(f["filter"],policy)
        else:
            need("filter" not in f)
            site = dict(line=f["site"]["line"],byteOffset=at)
            from .range_locations import verify
            if "expressionSite" in f:
                expr = f["expressionSite"]
                need(formula and f["context"]=="return" and _point(expr,path)
                     and at["start"]<expr["byteOffset"]["start"] and expr["byteOffset"]["end"]<=at["end"]
                     and f["statementSite"]["byteOffset"]["start"]==at["start"]
                     and at["end"]<=f["statementSite"]["byteOffset"]["end"])
                site = expr
            site,capture,execution = verify(f,site,policy,path,side["language"])
            if formula:
                from . import range_formula
                execution = range_formula.execution(execution)
            if policy["selection"]=="element":
                from . import range_elements
                execution = range_elements.verify(f,path,side["language"],execution)
            elif policy["selection"]=="divisor":
                from . import range_divisors
                execution = range_divisors.verify(f,path,side["language"],execution)
            from . import range_targets
            receiver = range_targets.verify(f,site,path,policy,side["language"])
            calls = _program_sites(f["program"],site["byteOffset"],path,policy.get("helpers"),
                                   capture=capture,context=f.get("context"),observer=policy.get("observer"),
                                   receiver=receiver)
            if "callers" in policy:
                from . import range_callers
                need("parameter" not in f)
                calls.extend(range_callers.inspect(f,path,policy,site,_program_sites))
                expected = range_callers.solve(f["program"],f["routes"],execution,side["language"])
            else:
                need(_point(f["parameter"],path) and f["parameter"]["byteOffset"]["end"]<=at["start"])
                expected = Machine(execution,side["language"]).solve(f["program"])
            if policy["selection"]=="divisor":
                expected = range_divisors.classify(expected)
            if formula:
                expected = range_formula.classify(expected,policy)
            if policy.get("callers")=="snapshot":
                range_callers.publish(expected,f["routes"],policy)
            need(digest(calls)==digest(f.get("calls",[])))
        need(digest(expected)==digest({k:f[k] for k in expected}))
        need(f["evidenceTag"]==digest({k:v for k,v in f.items() if k!="evidenceTag"}))
        return None,policy if sql else range_targets.model(policy,f)
    except (KeyError,TypeError,ValueError,IndexError,AttributeError,RecursionError):
        return "unverified",None
