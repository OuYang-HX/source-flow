"""Same-run channel identity for explicitly designated callback registrations."""
from copy import copy

from . import conditional_handles as branches, handle_syntax as syntax, normal_paths
from .arguments import _at
from .decision_errors import Exhausted, Unsupported
from .direct_calls import IndexLimit, Unresolved
from .event_order import _Unknown
from .guarded_events import _check
from .handle_exits import bare_return
from .handle_guards import split
from .handle_protocol import _bounded
from .predicates import parts
from .shape_schema import digest
from .structure import SyntaxIndexExhausted, enclosing, position

ASSUMPTIONS = [branches.ASSUMPTION,
               "one synchronous setup, stable local procedures, direct calls return normally",
               "registration records an integer channel and a named function, no dispatch during setup",
               "compare all registrations on the same run, including ones later replaced"]


def _plain(rows,lang,params,depth=0):
    """Reject shadowing even after a return or inside an infeasible arm."""
    _bounded(depth<=8,"callback nesting limit exceeded")
    for stmt in rows:
        if bare_return(stmt,lang) or lang=="python" and stmt.type=="pass_statement":
            continue
        branch = split(stmt,lang,params)
        if branch is not None:
            for arm in branch[2:]:
                _plain(arm,lang,params,depth+1)
        else:
            dest,expr,_ = syntax.statement(stmt,lang)
            _check(dest is None,"expected calls without local declarations")
            _,args = syntax.call(expr,lang)
            _check(all(a.type in ("identifier","method_reference") or not a.named_child_count for a in args),
                   "expected simple arguments")


class _Path:
    def __init__(self,callers,file,lang,owner,register):
        self.resolver,self.file,self.lang = callers.resolver,file,lang
        self.functions = syntax.module(callers.ev,file,lang,owner)
        self.register = register
        _check(register not in self.functions,"expected a supplied external registration")
        self.qualifier = owner.parent.parent.child_by_field_name("name").text if lang=="java" else None
        self.procedures,self.channels = {},{}
        self.events,self.sites = [],0
        self.owner = owner

    def procedure(self,fn):
        if fn not in self.procedures:
            _bounded(len(self.procedures)<32,"callback procedure limit exceeded")
            params,rows,_ = syntax.procedure(fn,self.lang,False)
            keys = tuple(syntax.identifier(p,self.lang) for p in params)
            _check(len(set(keys))==len(keys) and all(k!=self.qualifier
                   and k.decode("ascii") not in self.functions and k.decode("ascii")!=self.register for k in keys),
                   "shadowed callback name")
            self.procedures[fn] = params,keys,rows
        return self.procedures[fn]

    def start(self):
        params,keys,self.rows = self.procedure(self.owner)
        _plain(self.rows,self.lang,keys)
        return params

    def fork(self):
        child = copy(self)
        child.tests = self.tests.copy()
        child.events = self.events.copy()
        return child

    def charge(self,n=1):
        self.budget[0] -= n
        _bounded(self.budget[0]>=0,"callback work limit exceeded")

    def reference(self,arg):
        if self.lang=="java":
            tokens = parts(arg)
            _check(arg.type=="method_reference" and len(tokens)==3 and tokens[1].type=="::"
                   and tokens[0].type=="identifier" and tokens[0].text==self.qualifier,
                   "expected a same-class method reference")
            arg = tokens[2]
        name = syntax.identifier(arg,self.lang).decode("ascii")
        fn = self.functions.get(name)
        _check(fn is not None and fn!=self.owner and len(self.procedure(fn)[0])==1,
               "expected a local one-argument callback")
        return fn

    def number(self,node,env):
        if node.type=="identifier":
            key = syntax.identifier(node,self.lang)
            _check(key in env,"expected a constant channel")
            return env[key]
        syntax.request(node)
        return int(node.text)

    def advance(self,stmt,*,arm):
        self.visit(stmt,{},(self.owner,),())

    def visit(self,stmt,env,stack,sites):
        self.charge()
        if self.lang=="python" and stmt.type=="pass_statement":
            return
        dest,expr,_ = syntax.statement(stmt,self.lang)
        _check(dest is None,"expected a direct call")
        key,args = syntax.call(expr,self.lang)
        name = key.decode("ascii")
        sites += (position(expr),)
        if name==self.register:
            _check(len(args)==2,"expected a channel and a callback")
            value = self.number(args[0],env)
            fn = self.reference(args[1])
            self.sites += len(sites)
            _bounded(len(self.events)<96 and self.sites<=256,"callback event limit exceeded")
            token = self.channels.setdefault(value,len(self.channels))
            self.events.append(dict(channel=token,callback=position(fn),sites=list(sites)))
            return
        fn = self.functions.get(name)
        _check(fn is not None and fn not in stack,"unknown or recursive setup call")
        _bounded(len(stack)<=6,"callback call depth exceeded")
        target = self.resolver.resolve(self.file,expr)
        _check(target.file==self.file and target.unit==fn and tuple(args)==tuple(target.arguments),
               "ambiguous callback helper")
        _,keys,body = self.procedure(fn)
        _check(len(args)==len(keys),"unexpected helper arity")
        bindings = {k:self.number(a,env) for k,a in zip(keys,args,strict=True)}
        for row in body:
            self.visit(row,bindings,stack+(fn,),sites)


def selected(events,span):
    return next((i for i,e in enumerate(events) if len(e["sites"])==1
                 and e["sites"][0]["byteOffset"]==span),None)


def other(events,index):
    event = events[index]
    return next((i for i,e in enumerate(events) if e["callback"]==event["callback"]
                 and e["channel"]!=event["channel"]),None)


def _solve(initial,node):
    formals = initial.start()
    paths,reached,matching = [],[],[]
    points = count = 0
    span = position(node)["byteOffset"]
    for path,stmt in normal_paths.walk(initial,formals):
        points += path.sites
        count += len(path.events)
        _bounded(count<=branches._MAX_EVENTS and points<=branches._MAX_SITES,"callback evidence limit exceeded")
        idx = selected(path.events,span)
        if idx is not None:
            reached.extend(path.inputs)
            if other(path.events,idx) is not None:
                matching.extend(path.inputs)
        paths.append(dict(rows=path.inputs,tests=path.tests,events=path.events,
                          exit=position(stmt) if stmt else None,selected=idx))
    _check(reached,"expected a reachable direct registration")
    return dict(inputs=1<<len(formals),parameters=[position(p) for p in formals],paths=paths,
                reached=sorted(reached),matching=sorted(matching),comparison="present" if matching else "absent")


def describe(callers,file,node,lang,*,contract):
    reply = dict(kind="call-contexts",model=contract["model"],branches="zero-tests",status="unsupported",
                 comparison="unknown",complete=False,reasons=[],evidence=[],assumptions=list(ASSUMPTIONS))
    try:
        name,args = syntax.call(node,lang)
        owner = enclosing(node)
        _check(owner is not None and name.decode("ascii")==contract["register"] and len(args)==2,
               "select a direct registration")
        syntax.request(args[0])
        initial = _Path(callers,file,lang,owner,contract["register"])
        solution = _solve(initial,node)
        reply.update(solution,owner=_at(file,owner),site=_at(file,node),policyTag=digest(contract),
                     status="solved",complete=True)
        reply["evidenceTag"] = digest(reply)
    except (Exhausted,IndexLimit,SyntaxIndexExhausted,RecursionError) as exc:
        reply.update(status="exhausted",reasons=[str(exc) or "callback work limit exceeded"])
    except (_Unknown,Unsupported,Unresolved) as exc:
        reply.update(reasons=[str(exc) or "unverified setup"])
    return reply
