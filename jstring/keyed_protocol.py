"""Source-selected protocol state for open, possibly equal resource keys."""
from . import callback_bindings as calls,handle_syntax as syntax,handle_typestate,keyed_states,normal_paths
from .arguments import _at
from .decision_errors import Exhausted,Unsupported
from .direct_calls import IndexLimit,Unresolved
from .event_order import _Unknown
from .guarded_events import _check
from .handle_protocol import _bounded
from .shape_schema import digest
from .structure import SyntaxIndexExhausted,enclosing,position

NOTES = ["independent numeric identifiers, equality and zero tests only, values fixed on each path",
         "each key starts in state zero, transitions affect exactly that key, observation is read-only",
         "ordinary direct helpers, no hidden effects, transitions complete normally, explicit early returns"]


def bind(obj):
    from .call_contexts import _IDENTIFIER
    from .contracts import _require,_shape
    extra = ("entry",) if "entry" in obj else ()
    _shape(obj,"model","branches","use","allowed","transitions",*extra)
    table = obj["transitions"]
    _require(type(table) is dict and type(obj["use"]) is str and _IDENTIFIER.fullmatch(obj["use"])
             and obj["branches"]=="zero-tests" and obj["use"] not in table
             and handle_typestate._table(list(table.values()),False,obj["allowed"])
             and all(type(name) is str and _IDENTIFIER.fullmatch(name) for name in table),
             "expected distinct unary key operations and a bounded state table")
    if extra:
        _require(type(obj["entry"]) is str and _IDENTIFIER.fullmatch(obj["entry"])
                 and obj["entry"]!=obj["use"] and obj["entry"] not in table,"expected a distinct key entry")
    return dict(obj,transitions={k:list(table[k]) for k in sorted(table)})


class _Path(calls._Path):
    def __init__(self,callers,file,lang,owner,options,plans=None):
        self.use = options["use"]
        self.operations = {name:i for i,name in enumerate(options["transitions"])}
        self.plan,functions = None,None
        if plans is not None:
            from .keyed_batch import lookup
            functions,self.plan = lookup(plans,callers,file,lang,owner,options)
        self.prepare(callers,file,lang,owner,{self.use,*self.operations},functions)
        self.channels[0] = 0

    def call(self,stmt):
        if self.plan is None:
            return super().call(stmt)
        actions = self.plan.setdefault("actions",{})
        if stmt not in actions:
            actions[stmt] = super().call(stmt)
        return actions[stmt]

    def number(self,node,env):
        value = super().number(node,env)
        if node.type=="identifier":
            return value
        key = self.channels.setdefault(value,len(self.channels))
        _bounded(key<keyed_states.MAX_KEYS,"key identity limit exceeded")
        return key

    def record(self,name,args,env,sites):
        _check(len(args)==1,"expected a unary key action")
        event = dict(key=self.number(args[0],env),sites=list(sites))
        if name==self.use:
            event.update(role="use")
        else:
            event.update(role="transition",operation=self.operations[name])
        self.events.append(event)

    def trace(self,selected):
        if self.plan is not None and "signature" in self.plan:
            self.procedures[self.owner] = self.plan["signature"]
            params,keys,rows = self.plan["signature"]
        else:
            params,keys,rows = self.procedure(self.owner)
            calls._plain(rows,self.lang,keys)
            if self.plan is not None:
                self.plan["signature"] = params,keys,rows
        self.env = {k:-i-1 for i,k in enumerate(keys)}
        for i,stmt in enumerate(rows):
            if stmt.start_byte<=selected.start_byte and selected.end_byte<=stmt.end_byte:
                dest,expr,mode = syntax.statement(stmt,self.lang)
                _check(dest is None and mode=="call" and expr==selected,"select a top-level key observation")
                name,args = syntax.call(expr,self.lang)
                _check(name.decode("ascii")==self.use and len(args)==1,"select a unary key observation")
                self.number(args[0],self.env)
                self.rows = rows[:i+1]
                break
        else:
            raise Unsupported("missing key observation")
        paths = []
        for path,stop in normal_paths.walk(self,params):
            paths.append(dict(rows=path.inputs,tests=path.tests,events=path.events,exit=position(stop) if stop else None))
        return [position(p) for p in params],paths


def describe(callers,file,node,lang,*,contract,_plans=None):
    f = dict(kind="handle-state",model="keyed",branches="zero-tests",complete=False,
             comparison="unknown",status="unsupported",assumptions=list(NOTES),reasons=[])
    try:
        owner = enclosing(node)
        _check(owner is not None,"expected a local key observation")
        query = _Path(callers,file,lang,owner,contract,_plans)
        machine = handle_typestate.machine(contract)
        if "entry" in contract:
            from . import keyed_calls
            if query.plan is not None:
                from .keyed_batch import project
                program,result = project(query,contract["entry"],node,machine,query.plan)
            else:
                program = keyed_calls.compile_slice(query,contract["entry"],node)
                result = keyed_calls.summarize(program,machine)
            f["assumptions"].append(keyed_calls.NOTE)
            f.update(**result,entry=program[0]["scope"],program=program)
        else:
            params,paths = query.trace(node)
            f.update(**keyed_states.summarize(machine,paths,len(params)),parameters=params,paths=paths,
                     inputs=1<<len(params),owner=_at(file,owner))
        f.update(machine=machine,site=_at(file,node),complete=True,status="solved",policyTag=digest(contract))
        f["evidenceTag"] = digest(f)
    except (Exhausted,IndexLimit,SyntaxIndexExhausted,RecursionError) as exc:
        f.update(status="exhausted",reasons=[str(exc) or "keyed protocol limit exceeded"])
    except (_Unknown,Unsupported,Unresolved) as exc:
        f.update(reasons=[str(exc) or "unverified keyed observation"])
    return f
