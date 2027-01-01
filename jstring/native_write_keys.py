"""Project declared key writes through copied opaque native handles."""
from . import handle_guards, handle_syntax as syntax, native_text_plan as text
from .direct_calls import parameters
from .handle_exits import bare_return
from .model import children
from .predicates import parts
from .shape_layout import literal_text
from .shape_paths import CALL_DEPTH, FRAMES
from .shape_schema import limit, need
from .structure import enclosing
from .ticket_returns import _header
from .write_keys import _KeyRun

_MISSING = object()
_TYPES = "expected an opaque handle, text key or boolean flag"


def _formal(p,lang):
    parent = p.parent
    tokens = parts(parent)
    if lang=="rust":
        need(len(tokens)==3 and tokens[0]==p and tokens[1].type==":",_TYPES)
        kind = {b"i32":object,b"&str":str,b"bool":bool}.get(tokens[2].text)
    elif parent.type=="pointer_declarator":
        need(len(tokens)==2 and tokens[0].type=="*" and tokens[1]==p,_TYPES)
        decl = parts(parent.parent)
        need(len(decl)==3 and decl[2]==parent,_TYPES)
        text._const_char(*decl[:2])
        kind = str
    else:
        need(len(tokens)==2 and tokens[1]==p,_TYPES)
        kind = {b"int":object,b"_Bool" if lang=="c" else b"bool":bool}.get(tokens[0].text)
    need(kind,_TYPES)
    return kind


class NativeRun(_KeyRun):
    def rows(self):
        unit = enclosing(self.site)
        ev = self.view.evaluator
        self.functions = syntax.module(ev,self.file,self.lang,unit)
        text._check_file(ev.root_of(self.file),self.lang=="rust")
        self.create,self.write = (self.contract["handles"][k] for k in ("create","write"))
        self.reserved = set(self.functions) | {self.create,self.write}
        sink,_ = syntax.call(self.site,self.lang)
        self.reserved.add(sink.decode("ascii"))
        need(len(self.reserved)==len(self.functions)+3,"ambiguous handle operation")
        self.plans,self.ops = {},{}
        names,kinds,block = self.procedure(unit)
        indices = self.contract["flow"]["booleanInputs"]
        need(all(i<len(names) for i in indices),"missing flag parameter")
        for env in self.bindings(names,indices):
            need(all(type(env.get(k)) is t for k,t in zip(names,kinds,strict=True)),_TYPES)
            for v in env.values():
                if type(v) is str:
                    self.text_key(v)
            self.stack,self.trace,self.selected = [unit],[],_MISSING
            self.walk(block,env,set(),0)
            yield self.selected is not _MISSING,self.selected,self.trace,len(self.log)

    def text_key(self,value):
        limit(len(value)<=128)
        need(self.lang=="rust" or value.isascii() and "\0" not in value,
             "expected plain ASCII keys without embedded terminators")
        return value

    def name(self,node):
        key = syntax.identifier(node,self.lang).decode("ascii")
        need(key not in self.reserved,"shadowed handle operation")
        return key

    def procedure(self,fn):
        if fn not in self.plans:
            limit(fn.descendant_count<=2048)
            body,_ = _header(fn,self.lang,procedure=True)
            ps = parameters(fn,self.lang)
            limit(len(ps)<=8)
            names = tuple(self.name(p) for p in ps)
            self.plans[fn] = names,tuple(_formal(p,self.lang) for p in ps),children(body)
        return self.plans[fn]

    def operand(self,node,env):
        if node.type=="identifier":
            key = self.name(node)
            need(key in env,"unbound handle or key")
            return env[key]
        if node.type=="string_literal":
            return self.text_key(literal_text(node))
        name,args = syntax.call(node,self.lang)
        need(name.decode("ascii")==self.create and not args,"expected a fresh handle")
        return object()

    def call(self,node,env):
        name,args = syntax.call(node,self.lang)
        name = name.decode("ascii")
        limit(len(args)<=8)
        values = [self.operand(a,env) for a in args]
        if node==self.site:
            self.selected = values[self.contract["index"]]
            return True
        if name==self.write:
            need(len(values)==2 and type(values[0]) is object and type(values[1]) is str,_TYPES)
            self.observe_key(self.file,node.parent,*values)
            return False
        need(name in self.functions,"undeclared handle effect")
        self.calls += 1
        limit(self.calls<=FRAMES and len(self.stack)<=CALL_DEPTH)
        target = self.target(self.file,node)
        unit = target.unit
        need(unit==self.functions[name] and target.file==self.file and target.arguments==args
             and unit not in self.stack,"ambiguous or recursive handle call")
        names,kinds,block = self.procedure(unit)
        need(len(values)==len(names) and all(type(v) is t for v,t in zip(values,kinds,strict=True)),_TYPES)
        self.trace.append(self.events.setdefault((self.file,node,self.file,unit),len(self.events)))
        self.stack.append(unit)
        try:
            self.walk(block,dict(zip(names,values,strict=True)),set(),0)
        finally:
            self.stack.pop()
        return False

    def instruction(self,stmt,flags):
        if bare_return(stmt,self.lang):
            return "return",None,None,None
        branch = handle_guards.split(stmt,self.lang,flags,boolean=True)
        if branch:
            i,_,yes,no = branch
            return "if",flags[i].decode("ascii"),yes,no
        if stmt.type=="declaration" and parts(stmt)[0].text==b"const":
            dst,node = text._binding(stmt,False)
            need(len(parts(dst.parent))==2,"unsupported pointer qualifier")
            return "mutable",self.name(dst),node,str
        dst,node,mode = syntax.statement(stmt,self.lang)
        if dst is None:
            return mode,None,node,None
        typed = mode!="assign" and (self.lang!="rust" or stmt.child_by_field_name("type") is not None)
        return mode,self.name(dst),node,object if typed else None

    def walk(self,block,env,mutable,depth):
        limit(depth<=8 and len(block)<=96)
        for stmt in block:
            self.spend()
            if stmt not in self.ops:
                flags = tuple(k.encode("ascii") for k,v in env.items() if type(v) is bool)
                self.ops[stmt] = self.instruction(stmt,flags)
            mode,key,node,extra = self.ops[stmt]
            if mode=="return":
                return True
            if mode=="if":
                need(type(env.get(key)) is bool,_TYPES)
                if self.walk(node if env[key] else extra,env,mutable,depth+1):
                    return True
            elif mode=="call":
                if self.call(node,env):
                    return True
            else:
                value = self.operand(node,env)
                if mode=="assign":
                    need(key in mutable and type(env[key]) is type(value),_TYPES)
                else:
                    need(not depth and key not in env and (extra is None or type(value) is extra),_TYPES)
                    if mode=="mutable":
                        mutable.add(key)
                env[key] = value
        return False
