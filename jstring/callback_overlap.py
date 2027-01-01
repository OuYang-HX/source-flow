"""Resource overlap at two explicit registrations with independent callback inputs."""
from copy import copy

from . import callback_bindings as setup, handle_syntax as syntax, normal_paths
from .arguments import _at
from .decision_errors import Exhausted,Unsupported
from .direct_calls import IndexLimit,Unresolved
from .event_order import _Unknown
from .guarded_events import _check
from .handle_protocol import _bounded
from .shape_schema import digest
from .structure import SyntaxIndexExhausted,enclosing,position

ROLES = ("read","write","enter","leave")
VARIABLE = -1
_KEYS = 256
_COMMON = ["two unconditional registrations on different channels, ordinary direct calls return normally",
           "independent numeric inputs, zero/nonzero branches, selected callback first",
           "equal resource keys with at least one write, no implicit access or scheduling inference"]
NOTES = {"locks": _COMMON+["initially empty sets of balanced non-reentrant locks, compare at each access"],
         "mask": _COMMON+["the other channel may interrupt the selected access unless masked there, "
                          "initially empty idempotent channel masks"]}


def roles(options):
    if options["model"]=="callback-interrupt" and options.get("query")=="active":
        return ("open","close","enter","leave")
    return ROLES


def semantics(model):
    if model=="callback-interrupt":
        from . import callback_interrupt
        return "query",callback_interrupt.NOTES,callback_interrupt.summarize
    if model=="callback-schedule":
        from . import callback_schedule
        return "query",callback_schedule.NOTES,callback_schedule.summarize
    return "protection",NOTES,summarize


def bind(obj):
    from .call_contexts import _IDENTIFIER
    from .contracts import _require,_shape
    keys = ("register",*roles(obj))
    field,notes,_ = semantics(obj["model"])
    _shape(obj,"model",field,"branches",*keys)
    _require(type(obj[field]) is str and obj[field] in notes and obj["branches"]=="zero-tests"
             and all(type(obj[k]) is str and _IDENTIFIER.fullmatch(obj[k]) for k in keys)
             and len(set(obj[k] for k in keys))==len(keys),"expected distinct callback roles and a known protection or scheduling query")
    return dict(obj)


class _Access(setup._Path):
    def __init__(self,callers,file,lang,owner,contract):
        super().__init__(callers,file,lang,owner,contract)
        self.roles = {contract[key]:key for key in roles(contract)}
        self.external.update(self.roles)
        _check(self.external.isdisjoint(self.functions),"shadowed callback access role")
        self.channels[0] = 0

    def token(self,n):
        if n is None:
            return VARIABLE
        token = self.channels.setdefault(n,len(self.channels))
        _bounded(token<_KEYS,"callback key limit exceeded")
        return token

    def record(self,name,args,env,sites):
        _check(name in self.roles and len(args)==1,"expected a unary access role")
        key = self.token(self.number(args[0],env))
        self.events.append(dict(role=self.roles[name],key=key,sites=list(sites)))

    def trace(self,fn):
        state = copy(self)
        # Share only the declaration and key tables across callback invocations.
        state.events,state.sites = [],0
        params,keys,state.rows = state.procedure(fn)
        state.scope = fn
        state.env = {keys[0]:None}
        setup._plain(state.rows,self.lang,keys)
        paths = []
        for path,stmt in normal_paths.walk(state,params):
            paths.append(dict(rows=path.inputs,tests=path.tests,events=path.events,exit=position(stmt) if stmt else None))
        return dict(scope=_at(self.file,fn),inputs=2,parameters=[position(params[0])],paths=paths)

    def registrations(self,selected):
        _,_,rows = self.procedure(self.owner)
        _check(len(rows)==2,"expected exactly two registrations")
        found = []
        for stmt in rows:
            dst,expr,mode = syntax.statement(stmt,self.lang)
            _check(dst is None and mode=="call","expected direct setup calls")
            name,args = syntax.call(expr,self.lang)
            _check(name.decode("ascii")==self.register and len(args)==2,"expected registration with a channel")
            channel = self.token(self.number(args[0],{}))
            found.append((expr,channel,self.reference(args[1])))
        _check(found[0][1]!=found[1][1],"expected distinct channels")
        if selected==found[1][0]:
            found.reverse()
        _check(selected==found[0][0],"select an entire registration")
        return [dict(self.trace(fn),site=_at(self.file,expr),channel=channel) for expr,channel,fn in found]


def accesses(row,bit,locks,*,all_steps=False):
    """A concrete zero, an interned nonzero, or one arbitrary nonzero input."""
    held = set()
    result = []
    for i,event in enumerate(row["events"]):
        role,key = event["role"],event["key"]
        if role in ("read","write"):
            resource = 0 if key==VARIABLE and not bit else key
            result.append((i,role,resource,frozenset(held)))
        else:
            _check(key!=VARIABLE,"expected a constant protection key")
            if all_steps:
                result.append((i,role,key,frozenset(held)))
            entering = role=="enter"
            if locks:
                _check((key in held)!=entering,"unbalanced lock transition")
            if entering:
                held.add(key)
            else:
                held.discard(key)
    _check(not locks or not held,"held lock on callback exit")
    return result


def _index(events,locks):
    """Right-side access bitsets by resource, write status and held lock."""
    by_key,protected = {},{}
    nonzero = writes = 0
    for i,role,key,held in events:
        bit = 1<<i
        by_key[key] = by_key.get(key,0)|bit
        if key!=0:
            nonzero |= bit
        if role=="write":
            writes |= bit
        if locks:
            for lock in held:
                protected[lock] = protected.get(lock,0)|bit
    return by_key,nonzero,writes,protected


def candidates(role,key,index):
    by_key,nonzero,writes,_ = index
    bits = nonzero if key==VARIABLE else by_key.get(key,0)
    if key>0:
        bits |= by_key.get(VARIABLE,0)
    return bits & writes if role=="read" else bits


def _pair(left,index,locks,peer):
    protected = index[3]
    for i,role,key,held in left:
        if not locks and peer in held:
            continue
        bits = candidates(role,key,index)
        if locks:
            for lock in held:
                bits &= ~protected.get(lock,0)
        if bits:
            return [i,(bits & -bits).bit_length()-1]
    return None


def summarize(registrations,mode):
    locks = mode=="locks"
    first,second = registrations
    def partition(item):
        return {bit:accesses(part,bit,locks) for part in item["paths"] for bit in part["rows"]}
    left = partition(first)
    right = {k:_index(v,locks) for k,v in partition(second).items()}
    pairs = [_pair(left[i>>1],right[i&1],locks,second["channel"]) for i in range(4)]
    matching = [i for i,pair in enumerate(pairs) if pair is not None]
    return dict(inputs=4,matching=matching,witnesses=pairs,comparison="present" if matching else "absent")


def describe(callers,file,node,lang,*,contract):
    field,notes,solve = semantics(contract["model"])
    mode = contract[field]
    f = dict(kind="call-contexts",model=contract["model"],branches="zero-tests",
             assumptions=list(notes[mode]),comparison="unknown",complete=False,status="unsupported",reasons=[])
    f[field] = mode
    try:
        owner = enclosing(node)
        initial = _Access(callers,file,lang,owner,contract)
        registrations = initial.registrations(node)
        f.update(**solve(registrations,mode),registrations=registrations,policyTag=digest(contract),
                 owner=_at(file,owner),site=_at(file,node),status="solved",complete=True)
        f["evidenceTag"] = digest(f)
    except (Exhausted,IndexLimit,SyntaxIndexExhausted,RecursionError) as exc:
        f.update(status="exhausted",reasons=[str(exc) or "paired callback limit exceeded"])
    except (_Unknown,Unsupported,Unresolved) as exc:
        f.update(reasons=[str(exc) or "unsupported callback access"])
    return f
