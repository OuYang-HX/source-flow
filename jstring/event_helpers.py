"""Instantiate finite Boolean effect summaries only on rows reaching an observation."""
from .arguments import _at
from .decision_errors import Exhausted
from .direct_calls import parameters
from .handle_syntax import module
from .name_checks import _check, _name
from .ticket_returns import _binding, _header

NOTE = ("direct helpers in a stable, closed single-file module, positional Boolean arguments "
        "passed by value, no external rebinding or exceptional exits")
DEPTH, FRAMES, DEFINITIONS = 4, 32, 16


def _limit(ok):
    if not ok:
        raise Exhausted("event helper expansion limit exceeded")


def _project(groups, mask):
    # groups[j] contains all outer valuations mapped to local valuation j.
    rows = 0
    while mask:
        bit = mask & -mask
        rows |= groups[bit.bit_length()-1]
        mask ^= bit
    return rows


def _substitute(groups, live, actuals):
    """Partition caller rows by the tuple of Boolean arguments in source order."""
    images = [0]*(1<<len(actuals))
    table = [-1]*len(groups)
    for k,bits in enumerate(groups):
        if bits and live >> k & 1:
            index = 0
            for arg in actuals:
                index = (index<<1) | (arg >> k & 1)
            images[index] |= bits
            table[k] = index
    return images,table


def expand(flow,file,unit,contract,prefix,reached,arity):
    from .event_requirement import _indices, _program
    lang = unit.lang
    functions = module(flow.ev,file,lang,unit.node)
    _check(all(name.isascii() and name.isidentifier() for name in functions),
           "unsupported or ambiguously normalized helper name")
    markers = set(contract["events"]) | {contract["target"]}
    _check(not functions.keys() & markers, "a declared marker overlaps a local function")
    summaries,frames,events = {},[],[]
    stack = {unit.node}
    remaining = 8192

    def summary(fn):
        if fn not in summaries:
            _limit(len(summaries)<DEFINITIONS)
            _header(fn,lang,procedure=True)
            params = parameters(fn,lang)
            for p in params:
                _binding(_name(p),lang)
            child = flow.unit_for(fn,lang)
            js = bool(params) and contract.get("booleanInputs",False)
            formals,ops,_ = _program(flow,file,child,js,helpers=True)
            _check(tuple(formals)==params,"inconsistent helper signature")
            summaries[fn] = formals,ops
        return summaries[fn]

    def walk(operations,groups,parent):
        nonlocal remaining
        remaining -= (1+len(groups))*len(operations)
        _limit(remaining>=0)
        for call,name,live,arg in operations:
            active = _project(groups,live)
            if not active:
                continue
            if name in markers:
                _check(type(arg) is not tuple,"wrong action arity")
                if name==contract["target"]:
                    _check(arg is None,"observation arguments are not supported")
                    continue
                yes = None if arg is None else _project(groups,arg & live)
                origin = {}
                if parent>=0:
                    on = 0 if arg is None else arg & live
                    origin = dict(frame=parent,localOn=_indices(on),localOff=_indices(live^on))
                _limit(len(events)<64)
                events.append((call,name,active,yes,origin))
                continue

            # The marker parser verified an unshadowed plain identifier and
            # positional arguments. Only unique, top-level procedures may bind.
            fn = functions.get(name)
            _check(fn is not None and fn not in stack, "unknown or recursive event helper")
            _check(lang not in ("c","cpp") or fn.end_byte<=call.start_byte,
                   "expected an earlier helper definition")
            _limit(len(stack)<=DEPTH and len(frames)<FRAMES)
            args = () if arg is None else arg if type(arg) is tuple else (arg,)
            params,ops = summary(fn)
            _check(len(args)==len(params),"inconsistent helper argument count")
            inner,rows = _substitute(groups,live,args)
            index = len(frames)
            frames.append(dict(parent=parent,site=_at(file,call),declaration=_at(file,fn),
                               parameters=[_at(file,p) for p in params],rows=rows))
            stack.add(fn)
            walk(ops,inner,index)
            stack.remove(fn)

    walk(prefix,[(1<<i)&reached for i in range(1<<arity)],-1)
    return reversed(events),dict(helpers="direct",entry=_at(file,unit.node),
                                 frames=frames,callCount=len(frames))
