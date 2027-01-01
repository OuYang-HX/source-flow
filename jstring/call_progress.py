"""Decide recursion at one whole call using reachable Boolean invocation states."""
from .arguments import _at
from .decision_errors import Exhausted, Unsupported
from .direct_calls import IndexLimit, Unresolved, parameters
from .event_helpers import _substitute
from .event_order import _Unknown
from .event_requirement import _program
from .guarded_events import _ScopeUnknown
from .handle_syntax import module
from .name_checks import _check, _name
from .structure import SyntaxIndexExhausted
from .ticket_returns import _binding, _header

_LIMIT = "Boolean call progress limit exceeded"
_INVALID = "unconfirmed invocation table"
_ASSUMPTIONS = (
    "ordinary closed single-file procedures with stable direct bindings",
    "immutable primitive Boolean parameters passed by value, acyclic control inside each body",
    "no hidden effects, exceptional exits or stack limits, all enclosing input rows considered",
)
_FUNCTIONS, _SITES, _DEPTH = 16, 64, 128


def unknown(reason):
    return dict(kind="call-progress",status="unsupported",complete=False,comparison="unknown",
                assumptions=[],reasons=[reason])


def _limit(ok):
    if not ok:
        raise Exhausted(_LIMIT)


def _prepare(flow,file,unit,selected):
    lang = unit.lang
    functions = module(flow.ev,file,lang,unit.node)
    _check(all(name.isascii() and name.isidentifier() for name in functions),"ambiguous procedure name")
    programs,numbers,pending = [],{},{}
    observation = None

    def compile_body(fn):
        nonlocal observation
        if fn in numbers:
            return numbers[fn]
        _limit(len(programs)<_FUNCTIONS)
        _header(fn,lang,procedure=True)
        params = parameters(fn,lang)
        for p in params:
            _binding(_name(p),lang)
        body = flow.unit_for(fn,lang)
        formals,ops,_ = _program(flow,file,body,bool(params) and lang=="javascript",helpers="recursive")
        _check(tuple(formals)==params,"inconsistent procedure signature")
        _limit(len(pending)+len(ops)<=_SITES)
        calls = []
        width = 1<<len(params)
        groups = [1<<i for i in range(width)]
        # Branches are disjoint in each row. Order siblings by lexical position.
        for call,name,live,values in sorted(ops,key=lambda c:c[0].start_byte):
            args = () if values is None else values if type(values) is tuple else (values,)
            _,table = _substitute(groups,live,args)
            if call==selected:
                observation = len(calls)
            item = dict(site=_at(file,call),target=-1,arity=len(args),rows=table)
            pending[id(item)] = fn,call,name
            calls.append(item)
        index = len(programs)
        numbers[fn] = index
        programs.append(dict(declaration=_at(file,fn),arity=len(params),calls=calls))
        return index

    def resolve(item):
        owner,call,name = pending[id(item)]
        fn = functions.get(name)
        _check(fn is not None,"unresolved direct procedure")
        _check(lang not in ("c","cpp") or fn==owner or fn.end_byte<=call.start_byte,
               "expected a visible procedure definition")
        item["target"] = compile_body(fn)

    compile_body(unit.node)
    _check(observation is not None,"select a standalone direct call")
    return programs,observation,resolve


def _solve(programs,observation,resolve=None):
    """A returning child can be reused. Only a repeated *active* state is a loop."""
    calls = programs[0]["calls"]
    selected = calls[observation]
    inputs = 1<<programs[0]["arity"]
    memo,stack,active = {},[],{}
    cycles,returns,bypassed,loop = [],[],[],[]

    def invoke(call,row):
        value = call["rows"][row]
        if value<0:
            return True
        if call["target"]==-1 and resolve is not None:
            resolve(call)
        index = call["target"]
        _check(0<=index<len(programs) and programs[index]["arity"]==call["arity"],_INVALID)
        state = index,value
        if state in memo:
            return memo[state]
        if state in active:
            if not loop:
                loop.extend([list(s) for s in stack[active[state]:]]+[list(state)])
            return False
        _limit(len(stack)<_DEPTH)
        active[state] = len(stack)
        stack.append(state)
        for child in programs[index]["calls"]:
            if not invoke(child,value):
                result = False
                break
        else:
            result = True
        stack.pop()
        del active[state]
        memo[state] = result
        return result

    prefix = calls[:observation]
    for row,value in enumerate(selected["rows"]):
        if value<0:
            bypassed.append(row)
            continue
        # An earlier non-return does not establish recurrence at this site.
        _check(all(invoke(item,row) for item in prefix),"a prior call prevents reaching the selection")
        (returns if invoke(selected,row) else cycles).append(row)
    _check(cycles or returns,"unreachable call")
    return dict(comparison="present" if cycles else "absent",inputs=inputs,states=len(memo),
                cycles=cycles,returns=returns,bypassed=bypassed,loop=loop)


def describe(flow,file,node,unit,*,contract):
    try:
        _check(unit is not None and node.type in {"call","call_expression","method_invocation"},
               "expected a whole call in a procedure")
        programs,observation,resolve = _prepare(flow,file,unit,node)
        answer = _solve(programs,observation,resolve)
        return dict(kind="call-progress",model=contract["model"],complete=True,status="solved",reasons=[],
                    assumptions=list(_ASSUMPTIONS),site=_at(file,node),programs=programs,
                    observation=observation,**answer)
    except (Exhausted,IndexLimit,SyntaxIndexExhausted,RecursionError) as exc:
        return dict(unknown(str(exc) or _LIMIT),status="exhausted")
    except (_Unknown,_ScopeUnknown,Unresolved,Unsupported) as exc:
        return unknown(str(exc) or _INVALID)


def _valid(programs,path,lang):
    from .review_inputs import _site
    from .review_queue import _clear
    if type(programs) is not list or not 1<=len(programs)<=_FUNCTIONS:
        return False
    spans = []
    count = 0
    for body in programs:
        if (not _clear(body) or not _site(body.get("declaration")) or body["declaration"]["file"]!=path
                or type(body.get("arity")) is not int or not 0<=body["arity"]<=6
                or type(body.get("calls")) is not list):
            return False
        loc = body["declaration"]["byteOffset"]
        spans.append((loc["start"],loc["end"]))
        count += len(body["calls"])
        if count>_SITES:
            return False
    ordered = sorted(spans)
    if any(a[1]>b[0] for a,b in zip(ordered,ordered[1:])):
        return False
    for i,body in enumerate(programs):
        last,end = spans[i]
        for call in body["calls"]:
            if (not _clear(call) or not _site(call.get("site")) or call["site"]["file"]!=path
                    or type(call.get("target")) is not int or not -1<=call["target"]<len(programs)
                    or type(call.get("arity")) is not int or not 0<=call["arity"]<=6
                    or type(call.get("rows")) is not list or len(call["rows"])!=1<<body["arity"]
                    or any(type(x) is not int or not -1<=x<1<<call["arity"] for x in call["rows"])):
                return False
            loc = call["site"]["byteOffset"]
            target = call["target"]
            if (not last<loc["start"]<loc["end"]<=end
                    or target>=0 and programs[target]["arity"]!=call["arity"]
                    or lang in ("c","cpp") and target not in (-1,i) and spans[target][1]>loc["start"]):
                return False
            last = loc["end"]
    return True


def check(f,side,path):
    """Replay every reachable negative row before deferring this question."""
    from .review_inputs import _site
    from .review_observations import _point
    from .review_queue import _rows
    if f.get("comparison")=="present":
        return "match",None
    fail = "unverified",None
    programs,obs,site = f.get("programs"),f.get("observation"),f.get("site")
    if (f.get("comparison")!="absent" or f.get("model")!="boolean" or f["assumptions"]!=list(_ASSUMPTIONS)
            or not _point(side,path) or side.get("matchByteOffset")!=side["byteOffset"]
            or not _site(site) or site["line"]!=side["line"] or site["byteOffset"]!=side["byteOffset"]
            or not _valid(programs,path,side["language"]) or type(obs) is not int
            or not 0<=obs<len(programs[0]["calls"]) or programs[0]["calls"][obs]["site"]!=site
            or type(f.get("inputs")) is not int or type(f.get("states")) is not int
            or not all(_rows(f.get(k),64) for k in ("cycles","returns","bypassed"))):
        return fail
    try:
        proof = _solve(programs,obs)
    except (_Unknown,Exhausted,RecursionError):
        return fail
    if any(f.get(k)!=v for k,v in proof.items()):
        return fail
    return None,"boolean"
