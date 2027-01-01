"""Trace a selected direct call's outgoing exception into its enclosing procedure.

Summaries are relative to the current frame. Prefixing each origin with the
local call ordinal distinguishes equal inputs to the very same helper.
"""
from itertools import product
from types import SimpleNamespace
from typing import NamedTuple

from . import handle_guards, handle_syntax as syntax, handle_unwind as unwind
from .arguments import _at
from .decision_errors import Exhausted, Unsupported
from .direct_calls import IndexLimit, Unresolved
from .event_order import _Unknown
from .guarded_events import _check
from .handle_exits import bare_return
from .handle_protocol import _bounded
from .shape_schema import digest
from .structure import SyntaxIndexExhausted, enclosing, position

ASSUMPTIONS = [unwind.branches.ASSUMPTION,
               "ordinary direct procedures with no implicit exceptions or outside effects",
               "standard unshadowed exception classes, no implicit transfers or destruction",
               "escaping means the selected call itself passes on the same throw occurrence to the enclosing exit"]
BOUNDARY = ASSUMPTIONS[:-1]+[
    "same explicit throw occurrence from any visit to the selected call through the named entry exit"]
LIMIT,FRAMES,DEPTH,STEPS = 96,128,6,1536


class _Raised(NamedTuple):
    name: str
    route: tuple


class _Function(unwind._Walk):
    def __init__(self,runner,owner):
        self.run = runner
        initial = SimpleNamespace(functions=runner.functions,external=(),resolver=runner.callers.resolver)
        super().__init__(runner.callers,runner.file,runner.lang,owner,initial)
        _,self.rows,_ = syntax.procedure(owner,self.lang,False,instance=runner.current is not None)
        _check(all(p.decode("ascii") not in runner.functions for p in self.params),
               "shadowed procedure identifier")
        self.lowered = {}

    @staticmethod
    def category_name(category):
        return category.name

    def jump(self,path,kind,site,**detail):
        self.run.steps += 1
        _bounded(self.run.steps<=STEPS and len(path.actions)<LIMIT,"exception trace limit exceeded")
        path.actions.append(dict(kind=kind,site=position(site),**detail))

    def argument(self,node):
        if node.type=="identifier":
            name = syntax.identifier(node,self.lang)
            _check(name in self.params,"expected a fixed formal argument")
            return self.params.index(name)
        syntax.request(node)
        return -1 if node.text==b"0" else -2

    def call(self,path,stmt):
        if stmt not in self.lowered:
            dst,node,mode = syntax.statement(stmt,self.lang)
            _check(dst is None and mode=="call","expected a direct procedure statement")
            name,args = syntax.call(node,self.lang,instance=self.run.current is not None)
            resolver = self.run.current or self.run.callers.resolver
            target = resolver.resolve(self.run.file,node)
            _check(target.file==self.run.file and target.unit==self.run.functions.get(name.decode("ascii"))
                   and len(target.params)==len(args) and target.arguments==args,"unverified exception callee")
            self.lowered[stmt] = node,target.unit,tuple(self.argument(a) for a in args)
        node,unit,sources = self.lowered[stmt]
        values = tuple(path.inputs[i] if i>=0 else int(i==-2) for i in sources)
        child,raised,depth = self.run.frame(unit,values)
        path.depth = max(path.depth,1+depth)
        index = len(path.actions)
        self.jump(path,"call",node,child=child,sources=list(sources))
        if raised:
            return unwind._Transfer("throw",stmt,_Raised(raised.name,(index,*raised.route)))
        return None

    def statement(self,path,stmt,depth,active):
        self.run.spend()
        if bare_return(stmt,self.lang):
            self.jump(path,"return",stmt)
            yield path,unwind._Transfer("return",stmt)
        elif stmt.type in ("raise_statement","throw_statement"):
            category = self.thrown(stmt,active)
            if type(category) is str:
                category = _Raised(category,(len(path.actions),))
                self.jump(path,"throw",stmt)
            else:
                self.jump(path,"again",stmt,origin=list(category.route))
            yield path,unwind._Transfer("throw",stmt,category)
        elif stmt.type=="try_statement":
            yield from self.protect(path,stmt,depth,active)
        elif self.lang=="python" and stmt.type=="pass_statement":
            yield path,None
        elif (test:=handle_guards.split(stmt,self.lang,self.params)) is not None:
            index,equal,yes,no = test
            taken = (path.inputs[index]==0)==equal
            self.jump(path,"test",stmt,parameter=index,equal=equal,taken=taken)
            yield from self.block(path,yes if taken else no,depth+1,active)
        else:
            yield path,self.call(path,stmt)

    def trace(self,inputs):
        path = SimpleNamespace(actions=[],env={},reserved=set(self.params),functions=self.run.functions,
                               external=(),inputs=inputs,depth=0)
        (_,stop), = self.block(path,self.rows,0,None)
        raised = stop.category if stop and stop.kind=="throw" else None
        return (dict(unit=position(self.owner),inputs=list(inputs),actions=path.actions,
                     result=list(raised.route) if raised else None),raised,path.depth)


class _Run:
    def __init__(self,callers,file,owner,lang,current=None):
        self.current = current
        self.callers,self.file,self.lang = callers,file,lang
        self.functions = syntax.module(callers.ev,file,lang,owner)
        self.cache,self.programs,self.stack,self.frames = {},{},set(),[]
        self.steps,self.budget = 0,8192

    def spend(self):
        self.budget -= 1
        _bounded(self.budget>=0,"exception call work limit exceeded")

    def program(self,unit):
        if unit not in self.programs:
            _bounded(len(self.programs)<32,"exception procedure limit exceeded")
            self.programs[unit] = _Function(self,unit)
        return self.programs[unit]

    def frame(self,unit,inputs):
        key = unit,inputs
        self.spend()
        _check(unit not in self.stack,"recursive exception propagation")
        _bounded(len(self.stack)<=DEPTH,"exception call depth limit exceeded")
        if key not in self.cache:
            self.stack.add(unit)
            try:
                result,raised,depth = self.program(unit).trace(inputs)
            finally:
                self.stack.remove(unit)
            _bounded(len(self.frames)<FRAMES,"exception summary limit exceeded")
            self.cache[key] = len(self.frames),raised,depth
            self.frames.append(result)
        row = self.cache[key]
        _bounded(len(self.stack)+row[2]<=DEPTH,"exception call depth limit exceeded")
        return row

    def solve(self,unit):
        size = len(self.program(unit).params)
        roots = [self.frame(unit,args)[0] for args in product((0,1),repeat=size)]
        return dict(roots=roots,frames=self.frames,inputs=len(roots),sourceSteps=8192-self.budget)


def project(solution,site):
    reached,propagated,exceptional,matching = [],[],[],[]
    frames = solution["frames"]
    for i,k in enumerate(solution["roots"]):
        root = frames[k]
        result = root["result"]
        if result is not None:
            exceptional.append(i)
        for j,event in enumerate(root["actions"]):
            if event["kind"]=="call" and event["site"]["byteOffset"]==site["byteOffset"]:
                reached.append(i)
                sent = frames[event["child"]]["result"]
                if sent is not None:
                    propagated.append(i)
                    if result==[j,*sent]:
                        matching.append(i)
                break
    _check(reached,"no selected invocation reached")
    return dict(reached=reached,propagated=propagated,exceptional=exceptional,matching=matching,
                comparison="present" if matching else "absent")


def nested_project(solution,site,owner):
    """Summarize arrivals per frame. Never unfold all paths through a shared child."""
    visits,thrown,escaped = [],[],[]
    frames = solution["frames"]
    for frame in frames:
        number,sent,crossed = 0,False,False
        result = frame["result"]
        for j,event in enumerate(frame["actions"]):
            if event["kind"]!="call":
                continue
            child = event["child"]
            focus = event["site"]["byteOffset"]==site["byteOffset"]
            if focus:
                _check(dict(file=site["file"],**frame["unit"])==owner,"wrong enclosing exception procedure")
            number = min(2,number+visits[child]+int(focus))
            sent |= thrown[child] or (focus and frames[child]["result"] is not None)
            if result and result[0]==j:
                # The local ordinal distinguishes two visits to the same
                # child summary. A later replacement has a different route.
                _check(frames[child]["result"]==result[1:],"changed exception origin")
                crossed = focus or escaped[child]
        visits.append(number)
        thrown.append(sent)
        escaped.append(crossed)
    roots = solution["roots"]
    reached = [i for i,k in enumerate(roots) if visits[k]]
    _check(reached,"no selected invocation reached from the named entry")
    matching = [i for i,k in enumerate(roots) if escaped[k]]
    return dict(reached=reached,visits=[visits[k] for k in roots],matching=matching,
                propagated=[i for i,k in enumerate(roots) if thrown[k]],
                exceptional=[i for i,k in enumerate(roots) if frames[k]["result"] is not None],
                comparison="present" if matching else "absent")


def describe(callers,file,node,lang,*,contract,_plans=None):
    reply = dict(kind="call-contexts",model=contract["model"],branches="zero-tests",status="unsupported",
                 comparison="unknown",complete=False,reasons=[],assumptions=list(ASSUMPTIONS))
    try:
        _check(lang in unwind.LANGUAGES,"unsupported exception language")
        syntax.call(node,lang,instance="receiver" in contract)
        owner = enclosing(node)
        site,point = _at(file,node),_at(file,owner)
        root,current = owner,None
        nested = "entry" in contract
        if nested:
            from .call_contexts import _Paths
            paths = _Paths(callers,file,lang)
            _,root = paths.entry(contract,"entry")
            current = paths.current
            if current:
                current.observe(file,node)
            else:
                paths.function((file,owner))
        key = "exception",file,root,lang,contract.get("receiver")
        solution = _plans.get(key) if _plans is not None else None
        if solution is None:
            solution = _Run(callers,file,root,lang,current).solve(root)
            if _plans is not None:
                from .call_contexts import remember
                remember(_plans,key,solution)
        if nested:
            projected = nested_project(solution,site,point)
            reply.update(entry=_at(file,root),entryKey=digest(contract["entry"]),assumptions=list(BOUNDARY))
            if current:
                current.evidence(reply,reply["assumptions"])
        else:
            projected = project(solution,site)
        reply.update(**solution,**projected,site=site,owner=point,complete=True,status="solved")
        reply["evidenceTag"] = digest(reply)
    except (Exhausted,IndexLimit,SyntaxIndexExhausted,RecursionError) as exc:
        reply.update(status="exhausted",reasons=[str(exc) or "exception propagation limit exceeded"])
    except (_Unknown,Unsupported,Unresolved) as exc:
        reply.update(reasons=[str(exc) or "unverified exception path"])
    return reply


def brief(f):
    result = dict(inputs=f["inputs"],reached=len(f["reached"]),sent=len(f["propagated"]),
                  exceptional=len(f["exceptional"]),matching=len(f["matching"]),frames=len(f["frames"]))
    if "visits" in f:
        result.update(entryLine=f["entry"]["line"],repeated=f["visits"].count(2))
    if f["matching"]:
        i = f["matching"][0]
        frame = f["frames"][f["roots"][i]]
        lines = []
        for j in frame["result"]:
            action = frame["actions"][j]
            lines.append(action["site"]["line"])
            if action["kind"]=="call":
                frame = f["frames"][action["child"]]
        result.update(example=i,lines=lines)
    return result
