"""Piecewise exact loop counts without enumerating the integers in an interval."""
from .decision_errors import Unsupported
from .loops import _COMPARE

MAX_INPUT = 1_000_000_000
MAX_INT = 2_147_483_647


def _need(ok, reason="unsupported interval recurrence"):
    if not ok:
        raise Unsupported(reason)


def _line(term):
    return term[0],term[2]


def _sub(left,right):
    return left[0]-right[0],left[1]-right[1]


def _at(form,n):
    return form[0]*n+form[1]


def _check(form,lo,hi,limit):
    _need(max(abs(_at(form,lo)),abs(_at(form,hi)))<=limit, "unconfirmed integer range")


def _partition(low,high,tests):
    # A linear sign can only change across its root. Give integer equality
    # its own segment. Four differences give at most nine pieces.
    starts = {low,high+1}
    for a,b in tests:
        if a:
            k = (-b)//a
            starts.update(p for p in (k,k+1) if low<p<=high)
    ordered = sorted(starts)
    for lo,after in zip(ordered,ordered[1:]):
        yield lo,after-1


def _translate(lo,hi,start,stop,delta,op,limit):
    stride = abs(delta)
    sign = 1 if delta>0 else -1
    _need(stride and (op=="!=" or op in ("<","<=") and delta>0
                      or op in (">",">=") and delta<0),"translation needs an exit proof")
    a,b = _sub(stop,start)
    a,b = sign*a,sign*b
    if op=="!=":
        _need(min(a*lo+b,a*hi+b)>0 and (a*lo+b)%stride==0
              and (lo==hi or a%stride==0),"boundary may be skipped")
    else:
        b += stride-int(op in ("<",">"))
    # The count is floor((a*n+b)/stride). When divisible, the exit
    # position is also affine. Otherwise enclose its possible overshoots.
    if lo==hi or a%stride==0:
        for n in (lo,hi):
            _need(abs(_at(start,n)+delta*((a*n+b)//stride))<=limit,"exit outside integer bounds")
    else:
        extra = stride-int(op in ("<",">"))
        _need(max(sign*_at(stop,n)+extra for n in (lo,hi))<=limit,"unconfirmed final increment")
    return a,b,stride


def _pieces(plan,low,high,limit):
    entry = plan["admission"]
    guard = _line(entry[1]) if entry else (0,0)
    op,term = plan["test"]
    start,stop = _line(plan["start"]),_line(term)
    x,q,k = plan["update"]
    first = x+q*start[0],k+q*start[1]
    diff = _sub(first,start)
    tests = [_sub(start,stop),_sub(first,stop),diff]
    if entry:
        _check(guard,low,high,limit)
        tests.append(_sub((1,0),guard))
    test = _COMPARE[op]

    def segment(lo,hi):
        if entry and _COMPARE[entry[0]](lo,_at(guard,lo)):
            return 0,-2,1
        _check(start,lo,hi,limit)
        _check(stop,lo,hi,limit)
        if not test(_at(start,lo),_at(stop,lo)):
            return 0,0,1
        _check(first,lo,hi,limit)
        if not test(_at(first,lo),_at(stop,lo)):
            return 0,1,1
        step = _at(diff,lo)
        if not step or q in (-1,0):
            return 0,-1,1
        _need(lo==hi or diff[0]==0,"nonconstant stride within interval")
        return _translate(lo,hi,start,stop,step,op,limit)

    result = []
    for lo,hi in _partition(low,high,tests):
        formula = list(segment(lo,hi))
        if result and result[-1][2:]==formula:
            result[-1][1] = hi
        else:
            result.append([lo,hi,*formula])
    return result


def solve(plan,model,low,high,maximum,lang):
    limit = 32767 if lang in ("c","cpp") else MAX_INT
    _need(-limit<=low<=high<=limit,"input outside integer model")
    segments = _pieces(plan,low,high,limit)
    finite = []
    repeat = None
    skipped = 0
    for lo,hi,a,b,d in segments:
        first,last = (a*lo+b)//d,(a*hi+b)//d
        if first==-2:
            skipped += hi-lo+1
        elif first==-1:
            if repeat is None:
                repeat = lo
        else:
            finite.extend((first,last))
    highest = max(finite,default=None)
    reached = repeat is not None or bool(highest)
    varies = bool(finite) and (repeat is not None or min(finite)!=highest)
    if model=="recurrence":
        match = repeat is not None
    elif model=="inputLimit":
        match = varies and (repeat is not None or highest>maximum)
    elif model=="bodyUpdate":
        match = reached and plan["write"] is not None
    else:
        match = reached and plan["selectedAction"]
    return dict(segments=segments,highestFinite=highest,firstRepeatingInput=repeat,skippedInputs=skipped,
                varies=varies,reached=reached,comparison="present" if match else "absent")


def certificate(f):
    pieces = f.get("segments")
    return ("counts" not in f and type(pieces) is list and 1<=len(pieces)<=9
            and all(type(piece) is list and len(piece)==5 and all(type(v) is int for v in piece)
                    for piece in pieces)
            and all(k in f and (f[k] is None or type(f[k]) is int) for k in ("highestFinite","firstRepeatingInput"))
            and type(f.get("skippedInputs")) is int)
