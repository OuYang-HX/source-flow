"""Lower the selected call and its pure, by-value integer helpers once per question."""
import operator

from . import handle_syntax as syntax
from .argument_sources import _CALL
from .arguments import _at
from .handle_exits import bare_return
from .handle_guards import split
from .handle_protocol import _bounded
from .name_checks import _check
from .predicates import parts
from .structure import enclosing
from .ticket_returns import _return_expression

_BINARY = {"+":operator.add,"-":operator.sub,"*":operator.mul}
_SKIP = object()


class Program:
    """Opaque local slots and syntax plans. Every invocation gets a fresh environment."""
    def __init__(self,callers,file,node,lang):
        self.resolver,self.file,self.lang = callers.resolver,file,lang
        self.node = node
        self.entry = enclosing(node)
        _check(self.entry is not None,"expected a local entry procedure")
        self.functions = syntax.module(callers.ev,file,lang,self.entry)
        key,self.arguments = syntax.call(node,lang)
        self.marker = key.decode("ascii")
        _check(self.marker not in self.functions and 1<=len(self.arguments)<=8,
               "select a supplied observation with positional arguments")
        self.plans,self.height,self.active,self.calls = {},{},[],[]
        self.left = 32768
        self.params,self.body = self.procedure(self.entry)
        self.memo = {}

    def name(self,node):
        key = syntax.identifier(node,self.lang)
        _check(key.decode("ascii") not in self.functions and key.decode("ascii")!=self.marker,
               "shadowed procedure or observation")
        return key

    def procedure(self,fn):
        _check(fn not in self.active,"recursive value helper")
        _bounded(len(self.active)<=6,"value helper depth exceeded")
        if fn in self.plans:
            return self.plans[fn]
        _bounded(len(self.active)+len(self.plans)<16,"too many value procedures")
        self.active.append(fn)
        self.height[fn] = 0
        helper = fn!=self.entry
        params,rows,result = syntax.procedure(fn,self.lang,helper)
        keys = tuple(self.name(p) for p in params)
        _check(len(set(keys))==len(keys),"duplicate formal")
        names = dict.fromkeys(keys,self.lang!="rust")
        body = self.block(rows,names,helper,0)
        if helper:
            body.append(("return",self.expr(result,names)))
        self.active.pop()
        self.plans[fn] = params,body
        return params,body

    def block(self,rows,names,helper,depth):
        _bounded(depth<=8,"choice nesting limit exceeded")
        plan = []
        for stmt in rows:
            if self.lang=="python" and stmt.type=="pass_statement":
                continue
            slots = tuple(names)
            branch = split(stmt,self.lang,slots)
            if branch is not None:
                index,equal,yes,no = branch
                plan.append(("if",slots[index],equal,
                             self.block(yes,names.copy(),helper,depth+1),
                             self.block(no,names.copy(),helper,depth+1)))
                continue
            if not helper and bare_return(stmt,self.lang):
                plan.append(("stop",))
                continue
            if helper and (stmt.type in ("return_statement","return_expression")
                    or self.lang=="rust" and stmt.type=="expression_statement"
                    and parts(stmt) and parts(stmt)[0].type=="return_expression"):
                plan.append(("return",self.expr(_return_expression(stmt,self.lang),names)))
                continue
            dst,expr,mode = syntax.statement(stmt,self.lang)
            if dst is None:
                _check(expr==self.node and not helper,"expected the selected observation as a statement")
                plan.append(("observe",tuple(self.expr(a,names) for a in self.arguments)))
            else:
                name = self.name(dst)
                _check(mode=="bind" or (mode=="assign")==(name in names),"unknown assignment")
                _check(names.get(name,True) and (not depth or name in names),
                       "expected a mutable outer slot")
                plan.append(("write",name,self.expr(expr,names)))
                names[name] = mode!="fixed"
        return plan

    def expr(self,node,names,depth=0):
        _bounded(depth<=24,"choice expression depth exceeded")
        if node.type=="identifier":
            key = self.name(node)
            _check(key in names,"unbound scalar")
            return "read",key
        if node.type in _CALL:
            key,args = syntax.call(node,self.lang)
            fn = self.functions.get(key.decode("ascii"))
            _check(fn is not None and fn!=self.entry,"expected a same-file value helper")
            _bounded(len(self.calls)<64,"value call limit exceeded")
            target = self.resolver.resolve(self.file,node)
            _check(target.file==self.file and target.unit==fn and tuple(args)==tuple(target.arguments)
                   and len(args)==len(target.params),"ambiguous value helper")
            self.calls.append(dict(call=_at(self.file,node),target=_at(self.file,fn)))
            params,_ = self.procedure(fn)
            # Cached subtrees must satisfy the depth limit at their new caller too.
            parent = self.active[-1]
            self.height[parent] = max(self.height[parent],1+self.height[fn])
            _bounded(self.height[parent]+len(self.active)-1<=6,"value helper depth exceeded")
            _check(len(params)==len(args),"unexpected helper arity")
            return "helper",fn,tuple(self.expr(a,names,depth+1) for a in args)
        if node.type in ("parenthesized_expression","binary_expression","binary_operator",
                         "unary_expression","unary_operator"):
            tokens = parts(node)
            if node.type=="parenthesized_expression":
                _check(len(tokens)==3 and tokens[0].type=="(" and tokens[2].type==")","invalid group")
                return self.expr(tokens[1],names,depth+1)
            if len(tokens)==2 and tokens[0].type=="-":
                return "-",("literal",0),self.expr(tokens[1],names,depth+1)
            _check(len(tokens)==3 and tokens[1].type in _BINARY,"unsupported integer operation")
            return tokens[1].type,self.expr(tokens[0],names,depth+1),self.expr(tokens[2],names,depth+1)
        syntax.request(node)
        return "literal",int(node.text)

    def charge(self):
        self.left -= 1
        _bounded(self.left>=0,"finite choice work exceeded")

    def value(self,expr,env,depth):
        self.charge()
        kind = expr[0]
        if kind=="read":
            return env[expr[1]]
        if kind=="literal":
            return expr[1]
        if kind=="helper":
            _bounded(depth<6,"value call depth exceeded")
            args = tuple(self.value(a,env,depth) for a in expr[2])
            fn = expr[1]
            key = fn,args
            if key not in self.memo:
                _bounded(len(self.memo)<512,"value summary limit exceeded")
                params,body = self.plans[fn]
                actuals = {p.text:v for p,v in zip(params,args,strict=True)}
                result = self.execute(body,actuals,depth+1)
                _check(type(result) is int,"incomplete helper return")
                self.memo[key] = result
            return self.memo[key]
        v = _BINARY[kind](self.value(expr[1],env,depth),self.value(expr[2],env,depth))
        _check(-32767<=v<=32767,"intermediate integer outside the exact domain")
        return v

    def execute(self,block,env,depth):
        for step in block:
            self.charge()
            kind = step[0]
            if kind=="if":
                side = step[3] if (env[step[1]]==0)==step[2] else step[4]
                result = self.execute(side,env,depth)
                if result is not None:
                    return result
            elif kind=="write":
                env[step[1]] = self.value(step[2],env,depth)
            elif kind=="observe":
                return tuple(self.value(expr,env,depth) for expr in step[1])
            elif kind=="stop":
                return _SKIP
            else:
                return self.value(step[1],env,depth)
        return None

    def observe(self,values):
        env = {p.text:v for p,v in zip(self.params,values,strict=True)}
        result = self.execute(self.body,env,0)
        return result if type(result) is tuple else None
