"""Walk a bounded, uniform-precision slice of pure drawing procedures."""
from fractions import Fraction
from typing import NamedTuple

from . import binary_value as bv, handle_syntax as syntax, native_text_plan
from .argument_sources import _CALL
from .arguments import _at
from .direct_calls import parameters
from .guarded_events import _ECMA, _check
from .handle_protocol import _bounded
from .model import children
from .predicates import parts
from .structure import enclosing
from .ticket_returns import _TS, _header, _number, _one, _return_expression

WIDE = _ECMA | {"python"}
FORMATS = {"binary64":64,"binary32":32}
LANGS = WIDE | {"c","cpp","java","rust","go"}
MAX_STEPS = 256
_TYPE = "expected a uniform, explicitly typed floating-point computation"
_BIND = "expected simple initialized local floating-point slots"
_DEPTH = "floating-point work limit exceeded"


class Value(NamedTuple):
    exact: Fraction
    stored: Fraction
    step: int


def _declared(node,kind,lang):
    p = parts(node)
    if lang=="go":
        _check(node.type=="var_declaration" and len(p)==2 and p[1].type=="var_spec",_BIND)
        v = parts(p[1])
        _check(len(v)==4 and v[1].text==kind and v[2].type=="=",_TYPE)
        return v[0],_one(v[3]),False
    if lang=="rust":
        _check(node.type=="let_declaration" and len(p) in (7,8) and p[-1].type==";",_BIND)
        mutable = len(p)==8
        _check(not mutable or p[1].type=="mutable_specifier",_BIND)
        _check(p[-5].type==":" and p[-4].text==kind and p[-3].type=="=",_TYPE)
        return p[-6],p[-2],not mutable
    if p and p[-1].type==";":
        p.pop()
    if lang in _ECMA:
        _check(node.type=="lexical_declaration" and len(p)==2 and p[0].type in ("let","const")
               and p[1].type=="variable_declarator",_BIND)
        v = parts(p[1])
        _check(len(v)==3 and lang!="arkts" or lang in _TS and len(v)==4 and _number(v[1]),_TYPE)
        _check(v[-2].type=="=",_BIND)
        return v[0],v[-1],p[0].type=="const"
    java = lang=="java"
    _check(node.type==("local_variable_declaration" if java else "declaration") and len(p) in (2,3),_BIND)
    fixed = len(p)==3
    _check(not fixed or p[0].text==(b"final" if java else b"const"),_TYPE)
    _check(p[-2].text==kind and p[-1].type==("variable_declarator" if java else "init_declarator"),_TYPE)
    v = parts(p[-1])
    _check(len(v)==3 and v[1].type=="=",_BIND)
    return v[0],v[2],fixed


class Arithmetic:
    def emit(self,op,node,exact,local,*args):
        _bounded(len(self.history)<MAX_STEPS,_DEPTH)
        stored = bv.rounded(local,self.bits)
        self.history.append(dict(op=op,rounding=bv.direction(stored-local),error=bv.direction(stored-exact),
                                 sources=[v.step for v in args],site=_at(self.file,node)))
        return Value(exact,stored,len(self.history)-1)


class Program(Arithmetic):
    def __init__(self,callers,file,node,lang,bits):
        _check(lang in LANGS and (lang not in WIDE or bits==64),_TYPE)
        self.callers,self.file,self.site,self.lang,self.bits = callers,file,node,lang,bits
        self.kind = {"go":f"float{bits}".encode(),"rust":f"f{bits}".encode(),"python":b"float"}.get(
            lang,b"float" if bits==32 else b"double")
        self.owner = enclosing(node)
        self.functions = syntax.module(callers.ev,file,lang,self.owner)
        if lang in ("c","cpp","rust"):
            native_text_plan._check_file(callers.ev.root_of(file),lang=="rust")
        selected,self.args = syntax.call(node,lang)
        _check(selected.decode("ascii") not in self.functions,"expected a distinct observation operation")
        self.reserved = set(self.functions)|{selected.decode("ascii")}
        _check(node.parent and node.parent.type=="expression_statement" and children(node.parent)==[node],
               "expected a direct observation statement")
        if lang=="go":
            _check(self.kind.decode() not in self.reserved,"shadowed floating type")
        self.functions_seen,self.history,self.calls = {},[],[]
        self.active = []
        self.work = 0

    def name(self,node):
        key = syntax.identifier(node,self.lang)
        _check(key.decode("ascii") not in self.reserved and not (self.lang=="go" and key==self.kind),
               "shadowed floating helper or type")
        return key

    def procedure(self,fn):
        if fn not in self.functions_seen:
            _bounded(fn.descendant_count<=2048 and len(self.functions_seen)<32,_DEPTH)
            body,_ = _header(fn,self.lang,procedure=fn==self.owner,scalar=self.kind)
            ps = parameters(fn,self.lang)
            _bounded(len(ps)<=8,_DEPTH)
            for p in ps:
                fields = parts(p.parent)
                if self.lang in ("c","cpp","java"):
                    _check(len(fields)==2 and fields[0].text==self.kind and fields[1]==p,_TYPE)
                elif self.lang=="rust":
                    _check(len(fields)==3 and fields[0]==p and fields[1].type==":" and fields[2].text==self.kind,_TYPE)
                elif self.lang=="go":
                    _check(len(fields)==2 and fields[0]==p and fields[1].text==self.kind,_TYPE)
                elif self.lang in _TS:
                    _check(len(fields)==2 and fields[0]==p and _number(fields[1]),_TYPE)
                elif self.lang=="python":
                    _check(p.parent.type=="parameters" or len(fields)==3 and fields[0]==p
                           and fields[1].type==":" and fields[2].text==b"float",_TYPE)
            rows = children(body)
            if self.lang=="go" and rows:
                _check(len(rows)==1 and rows[0].type=="statement_list",_BIND)
                rows = children(rows[0])
            _bounded(len(rows)<=96,_DEPTH)
            self.functions_seen[fn] = tuple(map(self.name,ps)),rows
        return self.functions_seen[fn]

    def literal(self,node):
        kind = {"java":"decimal_floating_point_literal","go":"float_literal","rust":"float_literal",
                "python":"float"}.get(self.lang,"number" if self.lang in _ECMA else "number_literal")
        _bounded(node.end_byte-node.start_byte<=1204,_DEPTH)
        _check(node.type==kind and node.text.isascii(),_TYPE)
        token = node.text.decode("ascii")
        if self.lang in ("java","c","cpp"):
            narrow = token.endswith(("f","F"))
            _check(narrow==(self.bits==32),_TYPE)
            if narrow or self.lang=="java" and token.endswith(("d","D")):
                token = token[:-1]
        if self.lang=="rust":
            _check(token.endswith(self.kind.decode()),_TYPE)
            token = token[:-3]
        _check(any(c in token for c in ".eE"),_TYPE)
        value = bv.decimal(token)
        result = self.emit("literal",node,value,value)
        _check(self.lang not in ("go","java") or not value or result.stored,"underflowing typed literal")
        return result

    def value(self,node,env,depth=0):
        self.work += 1
        _bounded(depth<=24 and self.work<=2048 and node.child_count<=64,_DEPTH)
        if node.type=="identifier":
            key = self.name(node)
            _check(key in env,"unbound floating-point value")
            return env[key]
        if node.type=="parenthesized_expression":
            return self.value(_one(node),env,depth+1)
        if node.type in ("binary_expression","binary_operator"):
            v = parts(node)
            _check(len(v)==3 and v[1].type in ("+","-","*","/"),_TYPE)
            # Go constant expressions have their own precision rules.
            if self.lang=="go":
                _check(all(x.type=="identifier" for x in (v[0],v[2])),_TYPE)
            a,b = (self.value(x,env,depth+1) for x in (v[0],v[2]))
            op = v[1].type
            return self.emit(op,node,bv.apply(op,a.exact,b.exact),bv.apply(op,a.stored,b.stored),a,b)
        if node.type in ("unary_expression","unary_operator"):
            v = parts(node)
            _check(len(v)==2 and v[0].type in ("+","-"),_TYPE)
            a = self.value(v[1],env,depth+1)
            return a if v[0].type=="+" else self.emit("negate",node,-a.exact,-a.stored,a)
        if node.type in _CALL:
            name,args = syntax.call(node,self.lang)
            _bounded(len(self.calls)<64 and len(self.active)<=6 and len(args)<=8,_DEPTH)
            fn = self.functions.get(name.decode("ascii"))
            _check(fn is not None and fn not in self.active,"unknown or recursive floating helper")
            target = self.callers.resolver.resolve(self.file,node)
            _check(target.file==self.file and target.unit==fn and target.arguments==args
                   and len(args)==len(target.params),"ambiguous floating helper")
            self.calls.append(dict(site=_at(self.file,node),target=_at(self.file,fn)))
            values = tuple(self.value(arg,env,depth+1) for arg in args)
            return self.execute(fn,values)
        return self.literal(node)

    def assign(self,stmt,env,fixed):
        py = self.lang=="python"
        if py or stmt.type in ("expression_statement","assignment_statement"):
            dst,val,mode = syntax.statement(stmt,self.lang)
            _check(dst and mode in ("bind","assign"),_BIND)
            key = self.name(dst)
            _check(key not in fixed and (py or key in env),_BIND)
        else:
            dst,val,immutable = _declared(stmt,self.kind,self.lang)
            key = self.name(dst)
            _check(key not in env,_BIND)
            if immutable:
                fixed.add(key)
        env[key] = self.value(val,env)

    def execute(self,fn,args=None,index=None):
        params,rows = self.procedure(fn)
        entry = fn==self.owner
        _check(rows and (not params if entry else len(params)==len(args)),_BIND)
        self.active.append(fn)
        env,fixed = ({},set()) if entry else (dict(zip(params,args,strict=True)),set(params))
        try:
            for stmt in (rows if entry else rows[:-1]):
                if stmt==self.site.parent:
                    _check(index<len(self.args)<=8,"missing floating-point argument")
                    return [self.value(a,env) for a in self.args][index]
                self.assign(stmt,env,fixed)
            _check(not entry,"selected call outside the ordinary prefix")
            expr = _return_expression(rows[-1],self.lang)
            value = self.value(expr,env)
            if expr.type=="identifier":
                return self.emit("copy",expr,value.exact,value.stored,value)
            return value
        finally:
            self.active.pop()
