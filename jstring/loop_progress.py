"""Finite interval of input values, closed-form progress for each admitted row."""
from .arguments import _at
from .decision_errors import Exhausted, Unsupported
from .iterations import _count
from .loop_progress_syntax import describe as syntax
from .loops import _COMPARE, _Unknown

MODELS = ("inputLimit","recurrence","bodyUpdate","operation")
LANGS = ("java","python","javascript","typescript","tsx","arkts","c","cpp","go","rust")
_ASSUMPTIONS = ("one stable primitive integer input in the specified inclusive interval",
                "ordinary execution, stable name bindings and no hidden conversions or preprocessing",
                "direct drawing operations always return without exceptions or changing loop state",
                "the specified operation, if any, is the project-designated cost marker")
_MAX_ROWS = 256


def unknown(reason):
    return dict(kind="loop-progress",status="unsupported",complete=False,comparison="unknown",
                assumptions=[],reasons=[reason])


def _portable(value):
    if not -32767<=value<=32767:
        raise Unsupported("counter outside portable signed bounds")
    return value


def _value(form,n,i=0):
    return _portable(form[0]*n+form[1]*i+form[2])


def _iterations(plan,n):
    admission = plan["admission"]
    if admission and _COMPARE[admission[0]](n,_value(admission[1],n)):
        return -2
    start = _value(plan["start"],n)
    op,bound = plan["test"]
    stop = _value(bound,n)
    test = _COMPARE[op]
    if not test(start,stop):
        return 0
    update = plan["update"]
    first = _value(update,n,start)
    if not test(first,stop):
        return 1
    if first==start or update[1]==0:
        return -1
    if update[1]==-1:
        # A reflection is its own inverse. Both states satisfied the guard.
        return -1
    # A nonzero translation must cross the exit while every visited integer
    # is representable. A skipped equality or a wrong direction is unknown.
    step = first-start
    try:
        count = _count(start,op,stop,step)
    except _Unknown as exc:
        raise Unsupported("no verified finite exit within the integer domain") from exc
    _portable(start+count*step)
    return count


def _solve(plan,model,low,high,maximum):
    if high-low+1>_MAX_ROWS:
        raise Exhausted("loop input interval limit exceeded")
    counts = [_iterations(plan,n) for n in range(low,high+1)]
    actual = set(counts)-{-2}
    varies = len(actual)>1
    reached = bool(actual-{0})
    if model=="recurrence":
        match = -1 in actual
    elif model=="inputLimit":
        match = varies and any(value==-1 or value>maximum for value in actual)
    elif model=="bodyUpdate":
        match = reached and plan["write"] is not None
    else:
        match = reached and plan["selectedAction"]
    return dict(counts=counts,varies=varies,reached=reached,comparison="present" if match else "absent")


def describe(view,file,node,lang,*,contract):
    try:
        if lang not in LANGS:
            raise Unsupported("unsupported loop language")
        plan = syntax(file,node,lang,contract.get("operation"))
        values = _solve(plan,contract["model"],contract["minParameter"],contract["maxParameter"],
                        contract.get("maximum"))
        return dict(kind="loop-progress",status="solved",complete=True,reasons=[],site=_at(file,node),
                    assumptions=list(_ASSUMPTIONS),plan=plan,**contract,**values)
    except Exhausted as issue:
        return dict(unknown(str(issue)),status="exhausted")
    except Unsupported as issue:
        return unknown(str(issue))


def _form(v,update=False):
    return (type(v) is list and len(v)==3 and all(type(x) is int for x in v)
            and abs(v[0])<=2 and abs(v[1])<=int(update) and abs(v[2])<=65534)


def _test(v):
    return type(v) is list and len(v)==2 and type(v[0]) is str and v[0] in _COMPARE and _form(v[1])


def _valid(plan,site,path,model):
    from .review_inputs import _site
    from .review_queue import _clear
    if (not _clear(plan) or not _form(plan.get("start")) or not _test(plan.get("test"))
            or not _form(plan.get("update"),True) or "admission" not in plan
            or plan["admission"] is not None and not _test(plan["admission"])
            or type(plan.get("selectedAction")) is not bool
            or not {"write","action","initializer"}<=plan.keys()
            or not _site(plan["initializer"]) or plan["initializer"]["file"]!=path
            or plan["initializer"]["byteOffset"]["end"]>site["byteOffset"]["start"]
            or plan["action"] is None and plan["write"] is None
            or plan["selectedAction"] and (model!="operation" or plan["action"] is None)
            or plan["write"] is None and plan["update"]!=[0,1,0]):
        return False
    last = site["byteOffset"]["start"]
    for point in (plan["action"],plan["write"]):
        if point is None:
            continue
        if (not _site(point) or point["file"]!=path or not last<point["byteOffset"]["start"]
                or point["byteOffset"]["end"]>site["byteOffset"]["end"]):
            return False
        last = point["byteOffset"]["end"]-1
    return True


def check(f,side,path):
    from .review_inputs import _site
    from .review_observations import _point
    if f.get("comparison")=="present":
        return "match",None
    fail = "unverified",None
    model,low,high = f.get("model"),f.get("minParameter"),f.get("maxParameter")
    maximum,operation = f.get("maximum"),f.get("operation")
    site,plan,counts = f.get("site"),f.get("plan"),f.get("counts")
    if (f.get("comparison")!="absent" or f["assumptions"]!=list(_ASSUMPTIONS)
            or side["language"] not in LANGS or model not in MODELS
            or type(low) is not int or type(high) is not int or not -32767<=low<=high<=32767
            or ("maximum" in f)!=(model=="inputLimit") or ("operation" in f)!=(model=="operation")
            or model=="inputLimit" and (type(maximum) is not int or not 0<=maximum<=65535)
            or model=="operation" and (type(operation) is not str or not 1<=len(operation)<=128
                                       or not operation.isascii() or not operation.isidentifier())
            or type(counts) is not list or len(counts)>_MAX_ROWS or any(type(n) is not int for n in counts)
            or type(f.get("varies")) is not bool or type(f.get("reached")) is not bool
            or not _point(side,path) or side.get("matchByteOffset")!=side["byteOffset"]
            or not _site(site) or site["file"]!=path or site["line"]!=side["line"]
            or site["byteOffset"]!=side["byteOffset"] or not _valid(plan,site,path,model)):
        return fail
    try:
        result = _solve(plan,model,low,high,maximum)
    except (Unsupported,Exhausted):
        return fail
    if any(f.get(k)!=v for k,v in result.items()):
        return fail
    return None,(model,low,high,maximum,operation)
