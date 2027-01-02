"""Continue an integer result obligation at each direct call of a returning wrapper."""
import re

from . import result_paths
from .arguments import _at
from .direct_calls import arguments, parameters
from .event_order import _Unknown
from .name_checks import _ECMA
from .range_links import declarations, path
from .range_program import need
from .result_events import Program
from .shape_schema import digest
from .structure import function_name
from .ticket_returns import _signature

NOTE = "follow unchanged integer returns into all visible direct callers in the supplied snapshot"
MAX_FRAMES,MAX_DEPTH = 32,6


def _body(unit,call):
    result_paths.limit(unit.node.descendant_count<=4096 and unit.node.end_byte-unit.node.start_byte<=262144)
    ir = unit.ir
    result_paths.limit(not ir.exhausted)
    if ir.reasons:
        raise _Unknown(ir.reasons[0])
    program = Program(ir,call)
    outcome = result_paths.solve(program,len(ir.slots),transfer=True)
    return program.events,len(ir.slots),outcome


def _identity(file,fn,lang,required):
    params = parameters(fn,lang)
    if lang=="java" or lang in _ECMA or required:
        try:
            _signature(fn,lang,params,exported=True)
        except _Unknown:
            if required:
                raise
            _signature(fn,lang,params,exported=True,procedure=True)
    name = function_name(fn,lang)
    need(name and name.isidentifier(),"expected a named status wrapper")
    return digest([file,name,len(params)]),len(params)


def capture(flow,file,node,unit,policy):
    lang = unit.lang
    reverse = None
    frames,outcomes = [],[]
    work = [(path(file),unit,node,())]
    for file,here,site,ancestors in work:
        current = here.node
        need(current not in ancestors,"recursive returned result")
        result_paths.limit(len(ancestors)<=MAX_DEPTH)
        events,slots,outcome = _body(here,site)
        forwards = bool(outcome["forwardPath"])
        identity,arity = _identity(file,current,lang,forwards)
        frame = dict(site=_at(file,site),owner=_at(file,current),identity=identity,arity=arity,
                     argumentCount=len(arguments(site,lang)),slots=slots,events=events,callers=[])
        frames.append(frame)
        outcomes.append(outcome)
        if not forwards:
            continue
        if reverse is None:
            reverse = declarations(flow.ev,file,lang,current,policy)[1].reverse
        edges = reverse.incoming(current,returns=True)
        need(edges,"forwarded result has no confirmed direct caller")
        for caller,call in edges:
            result_paths.limit(len(work)<MAX_FRAMES)
            other = flow.unit_for(caller,lang)
            need(len(arguments(call,lang))==arity,"wrong status wrapper arity")
            name = (call.child_by_field_name("object") if lang=="java" else call.child_by_field_name("function"))
            if name is not None and name.type=="identifier":
                need(not other.bindings.declaration(name),"shadowed status wrapper")
            frame["callers"].append(len(work))
            work.append((reverse.files[caller],other,call,(*ancestors,current)))
    return dict(frames=frames,**combine(frames,outcomes))


def _steps(frame,indices):
    return [dict(frame["events"][pc]["at"],file=frame["site"]["file"]) for pc in indices]


def combine(frames,outcomes):
    checks,exits,copies,example = [],[],[],[]
    routes = {0:[]}
    states = 0
    for i,(f,local) in enumerate(zip(frames,outcomes,strict=True)):
        file = f["site"]["file"]
        states += local["states"]
        result_paths.limit(states<=result_paths.MAX_STATES)
        for field,items in (("checks",checks),("uncheckedExits",exits),("copies",copies)):
            items.extend(dict(p,file=file) for p in local[field])
        if not example and local["uncheckedPath"]:
            example = routes[i]+_steps(f,local["uncheckedPath"])
        for caller in f["callers"]:
            routes[caller] = routes[i]+_steps(f,local["forwardPath"])
    result_paths.limit(len(checks)+len(exits)+len(copies)<=result_paths.MAX_SITES)
    need(checks or exits,"missing terminal status obligation")
    return dict(states=states,checks=checks,copies=copies,uncheckedExits=exits,uncheckedPath=example,
                comparison="present" if exits else "absent")


def replay(f):
    from .review_inputs import _member,_site
    frames = f["frames"]
    need(type(frames) is list and 1<=len(frames)<=MAX_FRAMES and frames[0]["site"]==f["site"]
         and frames[0]["argumentCount"]==f["arity"])
    ancestry,expected = [()], [f["arity"]]
    outcomes,model = [],[]
    for i,frame in enumerate(frames):
        need(i<len(ancestry) and type(frame) is dict and frame.keys()=={
             "site","owner","identity","arity","argumentCount","slots","events","callers"})
        site,owner = frame["site"],frame["owner"]
        arity,count,name = frame["arity"],frame["argumentCount"],frame["identity"]
        need(_site(owner) and _member(owner,site) and type(name) is str and re.fullmatch("[a-f0-9]{64}",name)
             and type(arity) is int and 0<=arity<=64 and type(count) is int and count==expected[i]
             and name not in ancestry[i] and len(ancestry[i])<=MAX_DEPTH)
        file = path(site["file"])
        events = frame["events"]
        local = result_paths.solve(result_paths.Replay(events,file),frame["slots"],transfer=True)
        a,b = events[0]["at"]["byteOffset"],site["byteOffset"]
        need(a["start"]<=b["start"]<b["end"]<=a["end"]
             and all(_member(owner,dict(e["at"],file=file)) for e in events))
        children = frame["callers"]
        need(type(children) is list and len(children)<=8 and bool(local["forwardPath"])==bool(children))
        seen = set()
        for k in children:
            need(type(k) is int and k==len(ancestry) and k<len(frames))
            key = digest(frames[k]["site"])
            need(key not in seen)
            seen.add(key)
            ancestry.append((*ancestry[i],name))
            expected.append(arity)
        model.append((file,name,arity,len(children)))
        outcomes.append(local)
    return combine(frames,outcomes),model
