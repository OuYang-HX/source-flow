"""Track allocation identity and offset together at an exact native return."""
from itertools import product

from .arguments import _at
from .decision_errors import Exhausted, Unsupported
from .region_program import (BINARY, FUNCTIONS, OBJECTS, OPERATIONS, ROWS, STEPS,
                             limit, need, prepare)

_ASSUMPTIONS = ("well-typed ordinary int objects and pointers in a closed C or C++ translation unit",
                "immutable declarations and direct calls without hidden effects, macros or external writes",
                "integer inputs in the declared inclusive range, positions counted in elements before return")
_MODELS = ("automatic","element")


def unknown(reason):
    return dict(kind="return-region",status="unsupported",complete=False,comparison="unknown",
                assumptions=[],reasons=[reason])


def _types(program,programs,regions,owner):
    """Check every operand, including arms the finite rows do not reach."""
    types = []
    params = program["parameters"]
    need(type(params) is list and len(params)<=6 and all(p in ("int","bool","pointer") for p in params))
    for op in program["instructions"]:
        need(type(op) is list and 2<=len(op)<=8 and type(op[0]) is str
             and all(type(v) is int and v>=0 for v in op[1:]))
        kind,n = op[:2]
        if kind=="base":
            need(len(op)==2 and n<len(regions) and regions[n]["owner"] in (-1,owner))
            if regions[n]["owner"]==-1:
                need(regions[n]["site"]["byteOffset"]["end"]<=program["declaration"]["byteOffset"]["start"])
            value = "pointer"
        elif kind=="input":
            need(len(op)==2 and n<len(params))
            value = "pointer" if params[n]=="pointer" else "int"
        elif kind=="int":
            need(len(op)==2 and n<=32767)
            value = "int"
        else:
            args = op[2:] if kind=="call" else op[1:]
            need(all(i<len(types) for i in args))
            ts = [types[i] for i in args]
            if kind=="call":
                need(n<len(programs))
                callee = programs[n]
                need(callee["declaration"]["byteOffset"]["end"]<=program["declaration"]["byteOffset"]["start"]
                     and ts==callee["parameters"],"invalid helper signature or order")
                value = "pointer"
            elif kind=="choose":
                need(len(ts)==3 and ts[0]=="int" and ts[1]==ts[2])
                value = ts[1]
            elif kind=="element":
                need(ts==["pointer"])
                value = "pointer"
            elif kind in ("unary+","unary-","unary!"):
                need(ts==["int"])
                value = "int"
            elif kind in BINARY:
                need(ts==["int","int"] or ts==["pointer","int"] and kind in ("+","-")
                     or ts==["int","pointer"] and kind=="+","unconfirmed pointer arithmetic")
                value = "pointer" if "pointer" in ts else "int"
            else:
                raise Unsupported("unknown position operation")
        types.append(value)
    bindings = program["initializers"]
    need(type(bindings) is list and len(bindings)<=64)
    for binding in bindings:
        need(type(binding) is list and len(binding)==2 and type(binding[0]) is int
             and 0<=binding[0]<len(types) and types[binding[0]]==binding[1])
    result = program["result"]
    need(type(result) is int and 0<=result<len(types) and types[result]=="pointer","expected a pointer return")


def _validate(programs,regions,path):
    from .review_inputs import _site
    from .review_queue import _clear
    def site(point):
        return _site(point) and point["file"]==path and point["byteOffset"]["end"]<=65536
    need(type(programs) is list and 1<=len(programs)<=FUNCTIONS
         and type(regions) is list and len(regions)<=OBJECTS)
    spans,count = [],0
    for p in programs:
        need(_clear(p) and site(p.get("declaration")) and site(p.get("site"))
             and {"instructions","initializers","result","parameters"}<=p.keys()
             and type(p["instructions"]) is list and type(p["parameters"]) is list)
        fn,ret = p["declaration"]["byteOffset"],p["site"]["byteOffset"]
        need(fn["start"]<ret["start"]<ret["end"]<fn["end"])
        spans.append((fn["start"],fn["end"]))
        count += len(p["instructions"])
    limit(count<=OPERATIONS)
    order = sorted(spans)
    need(all(a[1]<=b[0] for a,b in zip(order,order[1:])))
    seen = set()
    for r in regions:
        need(_clear(r) and site(r.get("site")) and r.get("storage") in ("automatic","static")
             and type(r.get("extent")) is int and 1<=r["extent"]<=32767
             and type(r.get("owner")) is int and -1<=r["owner"]<len(programs))
        offsets = r["site"]["byteOffset"]
        lo,hi = offsets["start"],offsets["end"]
        need((lo,hi) not in seen)
        seen.add((lo,hi))
        if r["owner"]==-1:
            need(r["storage"]=="static" and all(hi<=a or b<=lo for a,b in spans))
        else:
            start,_ = spans[r["owner"]]
            need(start<lo<hi<=programs[r["owner"]]["site"]["byteOffset"]["start"])
    for i,p in enumerate(programs):
        _types(p,programs,regions,i)


def _calculate(kind,a,b,regions):
    if type(a) is tuple or type(b) is tuple:
        if type(b) is tuple:
            a,b = b,a
        obj,offset = a
        offset += b if kind=="+" else -b
        need(0<=offset<=regions[obj]["extent"],"intermediate pointer outside object and end sentinel")
        return obj,offset
    if kind=="+":
        n = a+b
    elif kind=="-":
        n = a-b
    elif kind=="*":
        n = a*b
    else:
        return int({"==":a==b,"!=":a!=b,"<":a<b,"<=":a<=b,">":a>b,">=":a>=b}[kind])
    need(-32767<=n<=32767,"integer outside portable bounds")
    return n


def _solve(programs,regions,path,model,low,high):
    _validate(programs,regions,path)
    params = programs[0]["parameters"]
    need("pointer" not in params,"no extent for external pointer parameter")
    need("bool" not in params or 0<=low<=high<=1,"expected binary Boolean inputs")
    rows = (high-low+1)**len(params)
    limit(rows<=ROWS)
    remaining = STEPS
    answers,matching = [],[]

    def invoke(index,values):
        nonlocal remaining
        program = programs[index]
        memo = {}

        def read(register):
            nonlocal remaining
            if register in memo:
                return memo[register]
            remaining -= 1
            limit(remaining>=0)
            op = program["instructions"][register]
            kind,n = op[:2]
            if kind=="int":
                value = n
            elif kind=="input":
                value = values[n]
            elif kind=="base":
                value = n,0
            elif kind=="choose":
                value = read(op[2] if read(n) else op[3])
            elif kind=="call":
                value = invoke(n,[read(j) for j in op[2:]])
            elif kind=="element":
                value = read(n)
                need(value[1]<regions[value[0]]["extent"],"expected actual element")
            elif kind.startswith("unary"):
                x = read(n)
                value = int(not x) if kind=="unary!" else -x if kind=="unary-" else x
            else:
                value = _calculate(kind,read(n),read(op[2]),regions)
            memo[register] = value
            return value

        for register,_ in program["initializers"]:
            read(register)
        result = read(program["result"])
        origin = regions[result[0]]
        need(not index or origin["owner"]!=index or origin["storage"]=="static",
             "helper would return its own automatic storage")
        return result

    for i,values in enumerate(product(range(low,high+1),repeat=len(params))):
        obj,offset = invoke(0,values)
        region = regions[obj]
        answers.append([obj,offset])
        if (region["storage"]=="automatic" if model=="automatic" else offset==region["extent"]):
            matching.append(i)
    return dict(inputs=rows,matching=matching,positions=answers,steps=STEPS-remaining,
                comparison="present" if matching else "absent")


def describe(view,file,node,lang,*,contract):
    try:
        need(lang in ("c","cpp"),"expected C or C++")
        programs,regions = prepare(view,file,node)
        result = _solve(programs,regions,file,contract["model"],contract["minParameter"],contract["maxParameter"])
        return dict(kind="return-region",site=_at(file,node),complete=True,status="solved",reasons=[],
                    assumptions=list(_ASSUMPTIONS),programs=programs,regions=regions,**contract,**result)
    except (RecursionError,Exhausted) as exc:
        return dict(unknown(str(exc) or "return position budget exceeded"),status="exhausted")
    except Unsupported as exc:
        return unknown(str(exc))


def check(f,side,path):
    from .review_inputs import _site
    from .review_observations import _point
    from .review_queue import _rows
    if f.get("comparison")=="present":
        return "match",None
    fail = "unverified",None
    programs,regions,site = f.get("programs"),f.get("regions"),f.get("site")
    model,low,high = f.get("model"),f.get("minParameter"),f.get("maxParameter")
    positions = f.get("positions")
    if (f.get("comparison")!="absent" or f["assumptions"]!=list(_ASSUMPTIONS)
            or side["language"] not in ("c","cpp") or model not in _MODELS
            or type(low) is not int or type(high) is not int or not -32767<=low<=high<=32767
            or not _point(side,path) or side.get("matchByteOffset")!=side["byteOffset"]
            or not _site(site) or site["line"]!=side["line"] or site["byteOffset"]!=side["byteOffset"]
            or type(f.get("inputs")) is not int or type(f.get("steps")) is not int
            or not _rows(f.get("matching"),ROWS) or type(positions) is not list or len(positions)>ROWS
            or any(type(v) is not list or len(v)!=2 or any(type(j) is not int for j in v) for v in positions)):
        return fail
    try:
        result = _solve(programs,regions,path,model,low,high)
    except (Unsupported,Exhausted,RecursionError):
        return fail
    if site!=programs[0]["site"] or any(f.get(k)!=v for k,v in result.items()):
        return fail
    return None,(model,low,high)
