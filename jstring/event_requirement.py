"""Ask which inputs can reach a selected marker outside its allowed states."""
from collections import OrderedDict
from hashlib import sha256
import json
import re

from .arguments import _at
from .decision_errors import Exhausted, Unsupported
from .direct_calls import IndexLimit, Unresolved
from .event_order import OrderContract, _Unknown, _bind
from .guarded_events import _ScopeUnknown, _check, _compile
from .structure import SyntaxIndexExhausted


_ROLE = "action under the declared marker policy, require a corroborating observation"


def bind(obj):
    """Validate and detach an entire action alphabet before touching any source."""
    from .contracts import _array, _flag, _int, _require, _shape
    extra = ("booleanInputs",) if "booleanInputs" in obj else ()
    if "helpers" in obj:
        extra += ("helpers",)
        _require(type(obj["helpers"]) is str and obj["helpers"]=="direct","expected direct helpers")
    if "classify" in obj:
        extra += ("classify",)
        _require(type(obj["classify"]) is str and obj["classify"]=="markers","expected marker classification")
    _shape(obj,"target","events","allowed","initial",*extra)
    if "booleanInputs" in obj:
        _require(_flag(obj["booleanInputs"]),"expected explicit Boolean arguments")

    def name(value):
        _require(type(value) is str and len(value)<=64 and re.fullmatch("[A-Za-z_][A-Za-z_0-9]*",value),
                 "expected an ordinary marker name")
        return value

    target,actions = name(obj["target"]),obj["events"]
    _require(type(actions) is dict and 1<=len(actions)<=16 and target not in actions,
             "expected one to sixteen actions and a separate observation")
    width = None
    events = {}
    for key,raw in actions.items():
        name(key)
        _require(_array(raw,8),"empty transition")
        conditional = type(raw[0]) is list
        _require(not conditional or len(raw)==2,"expected false and true rows")
        rows = []
        for seq in (raw if conditional else [raw]):
            _require(_array(seq,8),"empty transition row")
            if width is None:
                width = len(seq)
            _require(len(seq)==width,"inconsistent state count")
            rows.append([_int(k,0,width-1) for k in seq])
        events[key] = rows if conditional else rows[0]
    allowed = [_int(k,0,width-1) for k in _array(obj["allowed"],width)]
    _require(allowed and len(set(allowed))==len(allowed),"expected distinct allowed states")
    return dict(target=target,events=events,initial=_int(obj["initial"],0,width-1),
                allowed=sorted(allowed),**{k:obj[k] for k in extra})


def unknown(reason):
    return dict(kind="event-requirement",complete=False,status="unsupported",comparison="unknown",
                assumptions=[],reasons=[reason],events=[],reached=[],violations=[])


def _program(flow, file, unit, js, *, helpers=False):
    """Only syntax and pure Boolean stores can be shared across contracts."""
    _check(unit is not None,"expected an ordinary function")
    cache = getattr(flow,"_marker_cache",None)
    if cache is None:
        cache = flow._marker_cache = OrderedDict()
    key = file,unit.node,js,helpers
    if key not in cache:
        _bind(flow,file,unit.node,unit,OrderContract(file,unit.node,unit.node),
              literal_returns=True,defer_rust_conditions=True,defer_rust_locals=True)
        graph = unit.cfg.describe(unit.node)
        _check(graph["complete"],"incomplete statement graph")
        if not 2<=len(graph["blocks"])<=256 or len(graph["edges"])>1024:
            raise Exhausted("event graph limit exceeded")
        markers = []
        slots,_,assumptions = _compile(flow,file,unit,graph,js,boolean_locals=True,markers=markers,
                                       positional_calls=helpers)
        cache[key] = slots,markers,assumptions
        if len(cache)>32:
            cache.popitem(last=False)
    cache.move_to_end(key)
    return cache[key]


def _indices(mask):
    out = []
    while mask:
        low = mask & -mask
        out.append(low.bit_length()-1)
        mask ^= low
    return out


def _key(contract):
    if "classify" in contract:
        contract = {key:value for key,value in contract.items() if key!="classify"}
    return sha256(json.dumps(contract,sort_keys=True,separators=(",",":")).encode()).hexdigest()


def _solve(file,node,contract,program,flow,unit):
    slots,markers,assumptions = program
    actions,target = contract["events"],contract["target"]
    order = {name:k for k,name in enumerate(sorted(actions))}
    tables = [actions[k] if isinstance(actions[k][0],list) else [actions[k]] for k in order]
    # A passive observation cannot mutate the state. Multiple observations
    # may share the same name, but this query selects an exact call node.
    at = next((i for i,(call,*_) in enumerate(markers) if call==node),None)
    if at is not None and "classify" in contract and markers[at][1] in order:
        _,name,_,arg = markers[at]
        index = order[name]
        _check(type(arg) is not tuple and (len(tables[index])==2)==(arg is not None),"wrong action arity")
        return dict(kind="event-requirement",status="solved",complete=True,reasons=[],
                    assumptions=[_ROLE],comparison="support",site=_at(file,node),policy=_key(contract),
                    action=index,arity=int(arg is not None))
    _check(at is not None and markers[at][1]==target and markers[at][3] is None,
           "expected the selected no-argument observation")
    reached = markers[at][2]
    allowed,initial = contract["allowed"],contract["initial"]
    # bad[s] contains all rows that would end outside the allowed set if
    # the prefix handed state s to the suffix already processed.
    bad = [0 if i in allowed else reached for i in range(len(tables[0][0]))]
    trace = []
    details = {}
    if "helpers" in contract:
        from .event_helpers import expand, NOTE
        steps,details = expand(flow,file,unit,contract,markers[:at],reached,len(slots))
        assumptions = [*assumptions,NOTE]
    else:
        steps = ((call,name,active,yes,{}) for call,name,active,yes in reversed(markers[:at]))
    for call,name,active,yes,origin in steps:
        active &= reached
        if not active:
            continue
        if name==target:
            _check(yes is None,"observation arguments are not supported")
            continue
        _check(name in order,"unmodeled action before observation")
        index = order[name]
        rows = tables[index]
        _check(type(yes) is not tuple and (len(rows)==2)==(yes is not None),"wrong action arity")
        on = 0 if yes is None else yes & active
        off = active ^ on
        bad = [(old & ~active) | (bad[rows[0][i]] & off) | (bad[rows[-1][i]] & on)
               for i,old in enumerate(bad)]
        trace.append(dict(action=index,site=_at(file,call),on=_indices(on),off=_indices(off),**origin))
    violations = _indices(bad[initial])
    return dict(kind="event-requirement",status="solved",complete=True,reasons=[],
                assumptions=[*assumptions,"plain unshadowed action names denote only the declared transitions",
                             "other observation calls are passive, every modeled call returns normally"],
                comparison="present" if violations else "absent",site=_at(file,node),
                policy=_key(contract),initial=initial,allowed=allowed,transitions=tables,
                parameters=[_at(file,p) for p in slots],inputs=1<<len(slots),
                reached=_indices(reached),excluded=_indices(((1 << (1<<len(slots)))-1) ^ reached),
                violations=violations,events=trace[::-1],eventCount=len(trace),**details)


def describe(flow,file,node,unit,*,contract):
    try:
        _check(node.type in {"call","call_expression","method_invocation"},"expected a marker call")
        js = contract.get("booleanInputs",False)
        _check(not js or unit and unit.lang=="javascript","Boolean input assumption is JavaScript-only")
        if js and "helpers" in contract:
            # A no-argument leaf may also be selected as a supporting action.
            from .direct_calls import parameters
            js = bool(parameters(unit.node,unit.lang))
        program = _program(flow,file,unit,js,helpers="helpers" in contract)
        return _solve(file,node,contract,program,flow,unit)
    except (Exhausted,IndexLimit,SyntaxIndexExhausted,RecursionError) as exc:
        return dict(unknown(str(exc) or "event requirement limit exceeded"),status="exhausted")
    except (_Unknown,_ScopeUnknown,Unresolved,Unsupported) as exc:
        return unknown(str(exc) or "unconfirmed event requirement")
