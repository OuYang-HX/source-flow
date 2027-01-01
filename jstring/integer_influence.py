"""Compare actual arguments for two executions of the same supplied call path."""
from .arguments import _at
from .decision_errors import Exhausted, Unsupported
from .direct_calls import IndexLimit, Unresolved
from .event_order import _Unknown
from .integer_contract import Tuples, domains_for, inspect_tuple, lower_tuple
from .range_program import need
from .shape_schema import digest
from .structure import position


def bind(obj):
    from .contracts import _int, _require, _shape
    from .range_links import options
    _require(type(obj) is dict and obj.get("model")=="integers","expected integer input influence")
    capture = "selection" in obj
    from .range_targets import validate
    validate(obj)
    extra = [k for k in ("helpers","callers","receiver") if k in obj]
    _shape(obj,"model","domains","mask","selection" if capture else "outputMask",*extra)
    options(obj)
    domains = domains_for(obj)
    mask = _int(obj["mask"],1,(1<<len(domains))-1)
    _require(any(lo<hi and mask & (1<<i) for i,(lo,hi) in enumerate(domains)),
             "at least one selected input must be able to vary")
    if capture:
        _require(obj["selection"]=="capture","select one whole argument or use outputMask")
    else:
        _int(obj["outputMask"],1,255)
    return dict(obj,domains=domains)


def _inspect(ev,point,path,policy,lang):
    from .review_observations import _point
    arity = ev["arity"]
    need(type(arity) is int and 1<=arity<=8,"expected one to eight integer arguments")
    if "selection" in policy:
        site,i = ev["callSite"],ev["argumentIndex"]
        need(_point(site,path) and type(i) is int and 0<=i<arity)
        mask,capture = 1<<i,(i,point)
    else:
        need("callSite" not in ev and "argumentIndex" not in ev)
        site,mask,capture = point,policy["outputMask"],None
        need(mask<1<<arity,"selected argument is outside this call")
    return mask,inspect_tuple(ev,site,path,policy,lang,arity=arity,capture=capture)


def _solve(policy,ev,lang,output):
    machine = Tuples(policy,lang,arity=ev["arity"])
    grid = machine.grid
    width = len(grid)
    selected = [i for i in range(len(policy["domains"])) if policy["mask"] & (1<<i)]
    contexts = {}
    for index,inputs in enumerate(grid):
        key = tuple(x for i,x in enumerate(inputs) if i not in selected)
        contexts.setdefault(key,[]).append(index)

    routes = ev.get("routes",[()])
    reached = changed = conditional = 0
    value_pair = reach_pair = value_example = reach_example = None
    for route,frames in enumerate(routes):
        seen = [None]*width
        for lo,hi,args in machine.parts(ev["program"],frames):
            need(0<=lo<=hi<width)
            projection = [v for i,v in enumerate(args) if output & (1<<i)]
            seen[lo:hi+1] = [projection]*(hi-lo+1)
            reached += hi-lo+1

        def witness(a,b):
            return ([route*width+a,route*width+b],
                    dict(route=route,beforeInputs=list(grid[a]),afterInputs=list(grid[b]),
                         before=seen[a],after=seen[b]))

        for members in contexts.values():
            first = skipped = different = None
            for i in members:
                if seen[i] is None:
                    if skipped is None:
                        skipped = i
                elif first is None:
                    first = i
                elif different is None and seen[first]!=seen[i]:
                    different = i
            if different is not None:
                changed += 1
                if value_pair is None:
                    value_pair,value_example = witness(first,different)
            if first is not None and skipped is not None:
                conditional += 1
                if reach_pair is None:
                    reach_pair,reach_example = witness(first,skipped)
    verdict = ("unreachable" if not reached else "changes" if changed
               else "reach-only" if conditional else "stable")
    return dict(comparison=verdict,selected=selected,inputOrder="parameters",outputMask=output,
                radices=[b-a+1 for a,b in policy["domains"]],witnessOrder="last-fastest",
                rows=width*len(routes),reached=reached,routeCount=len(routes),
                variedContexts=len(contexts)*len(routes),valueContexts=changed,reachContexts=conditional,
                changesValue=bool(changed),changesReach=bool(conditional),
                changeWitness=value_pair,reachWitness=reach_pair,changeExample=value_example,reachExample=reach_example)


def _pack(policy,ev,lang,site):
    path = site["file"]
    point = dict(line=site["line"],byteOffset=site["byteOffset"])
    output,calls = _inspect(ev,point,path,policy,lang)
    assumptions = ["independent inclusive integer intervals, signed int32 by-value operations",
                   "vary the selected parameters within one path, fix all other inputs",
                   "the group is supplied by the caller, no runtime provenance inferred"]
    if "callers" in policy:
        assumptions.append("only direct paths in the supplied caller scope")
    if "helpers" in policy:
        assumptions.append("only resolved integer helpers with no extra initialization or dispatch effects")
    if "receiver" in policy:
        from .range_targets import NOTE
        assumptions.append(NOTE)
    data = dict(kind="input-influence",model="integers",complete=True,status="solved",reasons=[],
                policy=policy,assumptions=assumptions,evidence=[site],**ev,**_solve(policy,ev,lang,output))
    if "helpers" in policy:
        data["calls"] = calls
    data["evidenceTag"] = digest(data)
    return data


def describe(flow,file,node,unit,*,contract):
    from .range_targets import selected as arguments
    from .input_influence import unknown
    from .range_locations import locate
    try:
        target,selected = node,{}
        if "selection" in contract:
            target,_,selected = locate(node,unit.lang,contract)
        args = arguments(target,unit.lang,contract)
        evidence = lower_tuple(flow,file,target,unit,contract)
        evidence.update(arity=len(args),**selected)
        return _pack(contract,evidence,unit.lang,_at(file,node))
    except (Unsupported,Exhausted) as issue:
        return dict(unknown(str(issue)),status=issue.reason.value)
    except (IndexLimit,RecursionError):
        return dict(unknown("integer influence limit exceeded"),status="exhausted")
    except (_Unknown,Unresolved):
        return unknown("unsupported integer arguments or declaration")


def check(f,side,path):
    from .review_inputs import _site
    if f.get("comparison")!="stable":
        return ("influence" if f.get("comparison") in ("changes","reach-only") else "unknown"),None
    try:
        policy = bind(f["policy"])
        site, = f["evidence"]
        need(side["language"]!="sql" and _site(site) and site["file"]==path
             and site["byteOffset"]==side["byteOffset"])
        keys = ("owner","parameters","program","arity","routes","callSite","argumentIndex","receiverSite")
        expected = _pack(policy,{k:f[k] for k in keys if k in f},side["language"],site)
        # A compact report omits examples. Stability requires all four to be null.
        given = dict(changeWitness=None,reachWitness=None,changeExample=None,reachExample=None)
        given.update(f)
        need(digest(expected)==digest(given))
        from .range_targets import model
        return None,model(policy,f)
    except (KeyError,ValueError,TypeError,IndexError,AttributeError,RecursionError):
        return "unverified",None
