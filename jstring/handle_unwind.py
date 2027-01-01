"""Finite explicit completion paths for local handle obligations.

A pending return/throw is suspended during cleanup. Only fallthrough restores
it. Split zero tests before interpreting either child, including inside cleanup.
"""
from typing import NamedTuple

from . import conditional_handles as branches, exception_routes as routes, handle_guards, handle_syntax
from .arguments import _atom
from .direct_calls import parameters
from .guarded_events import _ECMA, _check
from .handle_exits import bare_return
from .handle_protocol import _bounded
from .model import children
from .predicates import parts
from .structure import position

LANGUAGES = _ECMA | {"java","python","cpp"}
_MAX_JUMPS = 48
_BAD = "unsupported exception transfer"


class _Transfer(NamedTuple):
    kind: str
    stmt: object
    category: str = ""


def _jump(path,kind,site):
    path.charge()
    _bounded(len(path.jumps)<_MAX_JUMPS,"exception transfer limit exceeded")
    path.jumps += (dict(kind=kind,site=position(site),events=len(path.events),tests=len(path.tests)),)


def _rows(node,lang):
    _check(node and node.type==handle_guards._BLOCK[lang],_BAD)
    return children(node)


class _Walk:
    jump = staticmethod(_jump)

    @staticmethod
    def category_name(category):
        return category

    def __init__(self,callers,file,lang,owner,initial):
        _check(lang in LANGUAGES,_BAD)
        self.lang,self.owner = lang,owner
        self.typed = None
        if lang in ("java","python"):
            try:
                self.typed = routes._Analysis(callers,file,callers.unit_for(owner,lang))
            except routes._Unknown:
                _check(False,"uncertain exception type context")
            if lang=="python":
                _check(set(initial.external).isdisjoint(self.typed.shadowed),"shadowed handle operation")
        self.formals = parameters(owner,lang)
        _bounded(len(self.formals)<=branches._MAX_FORMALS,"path parameter limit exceeded")
        self.params = tuple(p.text for p in self.formals)
        initial.inputs = list(range(1<<len(self.params)))
        initial.tests,initial.jumps,initial.budget = [],(),[8192]
        self.initial = initial
        self.clauses = {}

    def thrown(self,stmt,active):
        values = children(stmt)
        _check(len(values)<=1 and not stmt.child_by_field_name("cause"),_BAD)
        if not values:
            _check(self.lang in ("cpp","python") and active,"missing active exception")
            return active[0]
        expr = _atom(values[0])
        if active and active[1] and expr.type=="identifier" and expr.text==active[1]:
            return active[0]
        if self.typed:
            try:
                return self.typed.fresh(stmt,expr).name
            except routes._Unknown:
                _check(False,"uncertain exception name")
        if self.lang=="cpp":
            handle_syntax.request(expr)
            return "int"
        if expr.type in ("number","string","true","false","null"):
            return "value"
        _check(expr.type=="new_expression",_BAD)
        typ,args = expr.child_by_field_name("constructor"),expr.child_by_field_name("arguments")
        _check(typ and typ.type=="identifier" and typ.text in
               (b"Error",b"RangeError",b"TypeError",b"SyntaxError",b"ReferenceError")
               and typ.text.decode() not in self.initial.functions and args
               and typ.text.decode() not in self.initial.external
               and typ.text.decode() not in self.initial.resolver._local_names(self.owner,self.lang)
               and children(expr)==[typ,args] and not children(args),_BAD)
        return "value"

    def handler(self,clause):
        if clause in self.clauses:
            return self.clauses[clause]
        if self.typed:
            _check(not any(c.type=="*" for c in parts(clause)),_BAD)
            try:
                accepted,alias = self.typed.pattern(clause)
            except routes._Unknown:
                _check(False,"uncertain handler type")
            alias = alias.encode() if alias else None
        elif self.lang=="cpp":
            items = parts(clause)
            _check(len(items)==3 and items[1].type=="parameter_list" and
                   [p.type for p in parts(items[1])]==["(","...",")"],_BAD)
            accepted,alias = None,None
        else:
            param = clause.child_by_field_name("parameter")
            body = clause.child_by_field_name("body")
            _check(children(clause)==([param,body] if param else [body]),_BAD)
            accepted,alias = None,handle_syntax.identifier(param,self.lang) if param else None
        self.clauses[clause] = accepted,alias
        return accepted,alias

    def handle(self,path,stop,handlers,depth):
        name = self.category_name(stop.category)
        names = {name}
        while self.typed and self.typed.parents[name]:
            name = self.typed.parents[name]
            names.add(name)
        for clause in handlers:
            accepted,alias = self.handler(clause)
            if accepted is not None and names.isdisjoint(accepted):
                continue
            if alias:
                _check(alias not in path.env and alias not in path.reserved and
                       alias.decode() not in path.functions and alias.decode() not in path.external,
                       "shadowed handler binding")
            self.jump(path,"catch",clause)
            body = _rows(routes._clause_body(clause),self.lang)
            yield from self.block(path,body,depth+1,(stop.category,alias))
            return
        yield path,stop

    def protect(self,path,stmt,depth,active):
        sequence = children(stmt)
        _check(2<=len(sequence)<=11,_BAD)
        body = _rows(sequence[0],self.lang)
        handlers,other,final = [],None,None
        for clause in sequence[1:]:
            if clause.type in ("except_clause","catch_clause") and not other and not final:
                handlers.append(clause)
            elif self.lang=="python" and clause.type=="else_clause" and not other and not final:
                other = clause
            elif clause.type=="finally_clause" and not final:
                final = clause
            else:
                _check(False,_BAD)
        for child,stop in self.block(path,body,depth+1,active):
            if stop and stop.kind=="throw":
                results = self.handle(child,stop,handlers,depth)
            elif stop is None and other:
                results = self.block(child,_rows(routes._clause_body(other),self.lang),depth+1,active)
            else:
                results = ((child,stop),)
            for current,pending in results:
                if not final:
                    yield current,pending
                    continue
                self.jump(current,"finally",final)
                now = (pending.category,None) if pending and pending.kind=="throw" else active
                cleanup = _rows(routes._clause_body(final),self.lang)
                for result,override in self.block(current,cleanup,depth+1,now):
                    self.jump(result,"end",final)
                    yield result,override or pending

    def statement(self,path,stmt,depth,active):
        path.charge()
        if bare_return(stmt,self.lang):
            self.jump(path,"return",stmt)
            yield path,_Transfer("return",stmt)
        elif stmt.type in ("raise_statement","throw_statement"):
            category = self.thrown(stmt,active)
            self.jump(path,"throw",stmt)
            yield path,_Transfer("throw",stmt,category)
        elif stmt.type=="try_statement":
            yield from self.protect(path,stmt,depth,active)
        elif self.lang=="python" and stmt.type=="pass_statement":
            yield path,None
        elif (test:=handle_guards.split(stmt,self.lang,self.params)) is not None:
            index,equal,yes,no = test
            path.charge(len(path.inputs))
            _bounded(len(path.tests)<branches._MAX_TESTS,"handle test limit exceeded")
            left,right = branches._partition(path.inputs,len(self.params),index,equal)
            other = path.fork() if left and right else path
            for child,rows,taken,body in ((path,left,True,yes),(other,right,False,no)):
                if rows:
                    child.inputs = rows
                    child.tests.append(dict(site=position(stmt),parameter=index,equal=equal,taken=taken))
                    yield from self.block(child,body,depth+1,active)
        else:
            path.advance(stmt,arm=bool(depth))
            yield path,None

    def block(self,path,body,depth,active):
        _bounded(depth<=8 and len(body)<=96,"protected block limit exceeded")
        continuing = [path]
        for stmt in body:
            next_paths = []
            for p in continuing:
                for child,stop in self.statement(p,stmt,depth,active):
                    if stop:
                        yield child,stop
                    else:
                        next_paths.append(child)
            if not next_paths:
                return
            continuing = next_paths
        for leaf in continuing:
            yield leaf,None


def exits(callers,file,lang,owner,options):
    initial = branches._Path(callers,file,lang,owner,options)
    run = _Walk(callers,file,lang,owner,initial)
    paths = []
    events = sites = 0
    for path,stop in run.block(initial,initial.rows,0,None):
        sites += path.sites
        events += len(path.events)
        _bounded(events<=branches._MAX_EVENTS and sites<=branches._MAX_SITES,"exit evidence limit exceeded")
        paths.append(dict(rows=path.inputs,tests=path.tests,exit=position(stop.stmt) if stop else None,
                          termination=stop.kind if stop else "fallthrough",jumps=list(path.jumps),
                          events=path.events,handles=path.states))
    paths.sort(key=lambda p:p["rows"][0])
    return [position(p) for p in run.formals],paths,len(initial.summaries)


def verified(part,file,prev,owner):
    """Replay each suspension in source order and forbid effects in transit."""
    from .review_observations import _point
    from .review_queue import _clear
    jumps,events,tests = part["jumps"],part["events"],part["tests"]
    if type(jumps) is not list or len(jumps)>_MAX_JUMPS:
        return False
    pend,stack,ev,test = None,[],0,0
    end = owner["byteOffset"]["end"]

    def interval(a,b,stop):
        if (type(a) is not int or type(b) is not int or not ev<=a<=len(events)
                or not test<=b<=len(tests) or pend and (ev!=a or test!=b)):
            return False
        for e in events[ev:a]:
            for p in (e["sites"] if e["role"]=="bind" else e["sites"][:1]):
                span = p["byteOffset"]
                if not prev<span["start"]<span["end"]<=stop:
                    return False
        return all(prev<t["site"]["byteOffset"]["start"]<stop for t in tests[test:b])

    for j in jumps:
        if not _clear(j) or not _point(j.get("site"),file):
            return False
        site,kind = j["site"],j["kind"]
        span = site["byteOffset"]
        at = span["end"] if kind=="end" else span["start"]
        # Nested Python suites can end at exactly the same byte.
        if (not (prev<at<=end or kind=="end" and prev==at) or span["end"]>end or stack and span["end"]>stack[-1][0]["byteOffset"]["end"]
                or not interval(j["events"],j["tests"],at)):
            return False
        prev,ev,test = at,j["events"],j["tests"]
        if kind in ("return","throw") and pend is None:
            pend = kind,site
        elif kind=="catch" and pend and pend[0]=="throw":
            pend = None
        elif kind=="finally" and len(stack)<8:
            stack.append((site,pend))
            pend = None
        elif kind=="end" and stack and stack[-1][0]==site:
            _,saved = stack.pop()
            pend = pend or saved
        else:
            return False
    return (not stack and interval(len(events),len(tests),end)
            and (part["termination"],part["exit"])==(pend or ("fallthrough",None)))
