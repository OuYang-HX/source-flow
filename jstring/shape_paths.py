"""Interpret only reached local statements, sharing a bounded heap within each input row."""
from __future__ import annotations

from itertools import product

from .arguments import _at
from .decision_errors import Exhausted, Unsupported
from .direct_calls import IndexLimit, Unresolved, parameters
from .predicates import parts
from .shape_collections import Java, Go, _one, _store
from .shape_layout import name, positional
from .shape_schema import DEPTH, limit, need
from .shape_source import Reader, _NAME, _key
from .structure import enclosing

LANGUAGES = ("javascript","typescript","tsx","arkts","python","go","java")
FRAMES, CALL_DEPTH, OPERATIONS = 96, 6, 8192
_DEFAULT, _NEXT, _VOID = object(),object(),object()
_CALLS = ("call","call_expression","method_invocation")


def _direct(n,lang):
    if n.type not in _CALLS:
        return False
    if lang=="java":
        return n.child_by_field_name("object") is None
    fn = n.child_by_field_name("function")
    return fn and fn.type=="identifier"


def _bool(v):
    need(type(v) is bool,"expected a declared boolean expression")
    return v


class _Script(Reader):
    def __init__(self,lang):
        super().__init__(lang)
        self.values = {}
        self.writes = 0
        self.constants = set()

    def local(self,key,stmt,depth):
        need(_NAME.fullmatch(key) and key.decode() in self.values,"unknown local in data path")
        return self.values[key.decode()]

    def value(self,node,stmt=None,depth=0):
        result = self.frame.special(node,depth)
        return super().value(node,stmt,depth) if result is _DEFAULT else result

    def _access(self,node,depth):
        seq = parts(node)
        if node.type in ("subscript","subscript_expression"):
            need(len(seq)==4 and seq[1].type=="[" and seq[3].type=="]")
            obj = self.value(seq[0],depth=depth+1)
            key = self.value(seq[2],depth=depth+1)
        else:
            need(node.type=="member_expression" and len(seq)==3 and seq[1].type==".")
            obj = self.value(seq[0],depth=depth+1)
            key = _key(seq[2])
        need(self.python or key!="__proto__")
        return obj,key

    def member(self,node,depth):
        obj,key = self._access(node,depth)
        if type(obj) is dict:
            need(type(key) is str and key in obj,"unresolved property read")
        else:
            need(type(obj) is list and type(key) is int and 0<=key<len(obj))
        return obj[key]

    def statement(self,stmt):
        seq = parts(stmt)
        declaration = stmt.type=="lexical_declaration"
        if declaration:
            need(len(seq) in (2,3) and seq[0].type in ("const","let") and seq[1].type=="variable_declarator")
            decl = parts(seq[1])
        else:
            need(stmt.type=="expression_statement" and len(seq) in (1,2)
                 and seq[0].type in ("assignment_expression","assignment"),"unsupported local effect")
            decl = parts(seq[0])
        need(len(decl)==3 and decl[1].type=="=")
        lhs,rhs = decl[0],decl[2]
        if lhs.type=="identifier":
            key = name(lhs)
            if declaration:
                need(key not in self.values and key not in self.frame.parameters,
                     "shadowed local declaration")
                if seq[0].type=="const":
                    self.constants.add(key)
            elif not self.python:
                need(key in self.values and key not in self.constants,"unsupported local rebind")
            self.values[key] = self.value(rhs)
            return
        need(not declaration)
        if self.python:
            # Python evaluates the right side before the assignment target.
            value = self.value(rhs)
            obj,key = self._access(lhs,0)
        else:
            obj,key = self._access(lhs,0)
            value = self.value(rhs)
        _store(self,stmt,obj,key,value)
        self.writes += 1


class _Typed:
    def value(self,node,depth):
        result = self.frame.special(node,depth)
        return super().value(node,depth) if result is _DEFAULT else result


class _Java(_Typed, Java):
    pass


class _Go(_Typed, Go):
    pass


class Frame:
    def __init__(self,run,file,unit,formals,bindings):
        self.run,self.file,self.unit = run,file,unit
        self.lang = run.lang
        self.parameters = set(formals)
        if self.lang=="java":
            reader = run.java_reader(self.lang,run.contract)
            reader.mutable = run.heap
        elif self.lang=="go":
            reader = _Go(self.lang,run.contract)
        else:
            reader = _Script(self.lang)
        reader.frame = self
        if hasattr(run,"observe_key"):
            reader.key_observer = run.observe_key
        reader.values.update(bindings)
        self.reader = reader

    def value(self,node,depth=0):
        return self.reader.value(node,depth=depth)

    def is_helper(self,node):
        if _direct(node,self.lang):
            return True
        if self.lang!="java" or node.type!="method_invocation":
            return False
        receiver = node.child_by_field_name("object")
        if not receiver or receiver.type!="identifier":
            return False
        key = name(receiver)
        return (key not in self.parameters and key not in self.reader.values
                and key not in ("Map","List","Collections"))

    def special(self,node,depth):
        self.run.spend()
        limit(depth<=DEPTH)
        kind = node.type
        if self.is_helper(node):
            value = self.call(node,depth)
            need(value is not _VOID,"expected explicit helper return")
            return value
        if kind=="parenthesized_expression":
            seq = parts(node)
            need(len(seq)==3)
            return self.value(seq[1],depth+1)
        if kind in ("not_operator","unary_expression","unary_operator"):
            seq = parts(node)
            if len(seq)==2 and seq[0].type in ("not","!"):
                return not _bool(self.value(seq[1],depth+1))
        if kind in ("boolean_operator","binary_expression"):
            seq = parts(node)
            need(len(seq)==3 and seq[1].type in ("and","or","&&","||"),"unsupported condition")
            left = _bool(self.value(seq[0],depth+1))
            if left==(seq[1].type in ("or","||")):
                return left
            return _bool(self.value(seq[2],depth+1))
        if kind in ("ternary_expression","conditional_expression"):
            if self.lang=="python":
                seq = parts(node)
                need(len(seq)==5 and seq[1].type=="if" and seq[3].type=="else")
                yes,test,no = seq[0],seq[2],seq[4]
            else:
                test,yes,no = (node.child_by_field_name(k) for k in ("condition","consequence","alternative"))
                need(test and yes and no)
            return self.value(yes if _bool(self.value(test,depth+1)) else no,depth+1)
        if kind in ("subscript","subscript_expression","member_expression") and isinstance(self.reader,_Script):
            return self.reader.member(node,depth)
        return _DEFAULT

    def call(self,node,depth):
        run = self.run
        limit(len(run.stack)<=CALL_DEPTH and run.calls<FRAMES)
        run.calls += 1
        target = run.target(self.file,node)
        if self.lang=="java" and node.child_by_field_name("object"):
            need(any(c.type=="modifiers" and any(m.type=="static" for m in parts(c))
                     for c in target.unit.children),"expected a static class helper")
        need(target.unit not in run.stack,"recursive helper")
        need(len(target.arguments)<=8 and run.view.evaluator.language_of(target.file)==self.lang,
             "unsupported cross-language or wide helper")
        actuals = [self.value(a,depth+1) for a in target.arguments]
        names = [name(p) for p in target.params]
        need(len(set(names))==len(names) and len(actuals)==len(names))
        call = (self.file,node,target.file,target.unit)
        if call not in run.events:
            run.events[call] = len(run.events)
        run.trace.append(run.events[call])
        frame = Frame(run,target.file,target.unit,names,dict(zip(names,actuals)))
        v = frame.execute()
        return _VOID if v is _NEXT else v

    def execute(self):
        limit(len(self.run.stack)<=CALL_DEPTH and self.unit.end_byte-self.unit.start_byte<=65536)
        self.run.stack.append(self.unit)
        try:
            return self.block(self.unit.child_by_field_name("body"),0)
        finally:
            self.run.writes += self.reader.writes
            self.run.stack.pop()
            self.reader.frame = None

    def block(self,block,depth):
        limit(depth<=DEPTH)
        need(block and block.type in ("statement_block","block"),"expected a plain function block")
        limit(block.child_count<=260)
        statements = [n for n in parts(block) if n.is_named]
        if self.lang=="go" and statements:
            need(len(statements)==1 and statements[0].type=="statement_list")
            limit(statements[0].child_count<=260)
            statements = [n for n in parts(statements[0]) if n.is_named]
        names = set(self.reader.values)
        for stmt in statements:
            outcome = self.statement(stmt,depth)
            if outcome is not _NEXT:
                return outcome
        if depth and self.lang!="python":
            for key in self.reader.values.keys()-names:
                self.reader.values.pop(key)
        return _NEXT

    def statement(self,stmt,depth):
        run = self.run
        run.spend()
        limit(depth<=DEPTH and stmt.child_count<=128)
        if stmt==run.site.parent:
            values = [self.value(arg) for arg in run.args]
            run.value = values[run.contract["index"]]
            return _VOID
        if stmt.type=="return_statement":
            seq = [v for v in parts(stmt) if v.is_named]
            need(len(seq)<=1)
            if not seq:
                return _VOID
            return self.value(_one(seq[0]) if seq[0].type=="expression_list" else seq[0])
        if stmt.type=="if_statement":
            test,yes,no = (stmt.child_by_field_name(k) for k in ("condition","consequence","alternative"))
            need(test and yes and not stmt.child_by_field_name("initializer")
                 and len(stmt.children_by_field_name("alternative"))<=1,"unsupported condition")
            choice = _bool(self.value(test))
            branch = yes if choice else no
            if not branch:
                return _NEXT
            if branch.type=="else_clause":
                alternatives = [child for child in parts(branch) if child.is_named]
                need(len(alternatives)==1)
                branch = alternatives[0]
            if branch.type=="if_statement":
                return self.statement(branch,depth+1)
            return self.block(branch,depth+1)
        if stmt.type=="expression_statement":
            expr = parts(stmt)[0]
            if self.is_helper(expr):
                self.call(expr,0)
                return _NEXT
        self.reader.statement(stmt)
        return _NEXT


class Run:
    java_reader = _Java
    accept_site = staticmethod(_direct)

    def __init__(self,view,file,site,lang,contract):
        self.view,self.file,self.site,self.lang,self.contract = view,file,site,lang,contract
        self.stack,self.events = [],{}
        self.calls,self.steps = 0,0
        self.args = positional(site,lang)
        need(site.parent and site.parent.type in ("expression_statement","return_statement")
             and self.accept_site(site,lang) and contract["index"]<len(self.args)<=8,
             "expected an exact direct call statement")

    def spend(self):
        self.steps += 1
        limit(self.steps<=OPERATIONS)

    def target(self,file,node):
        self.view._ensure_resolver()
        return self.view._resolver.resolve(file,node)

    def rows(self):
        unit = enclosing(self.site)
        formals = [name(p) for p in parameters(unit,self.lang)]
        indices = self.contract["flow"]["booleanInputs"]
        need(len(formals)==len(set(formals)) and all(i<len(formals) for i in indices),
             "invalid input binding")
        for bindings in self.bindings(formals,indices):
            self.heap,self.trace,self.writes,self.value = {},[],0,_NEXT
            Frame(self,self.file,unit,formals,bindings).execute()
            yield self.value is not _NEXT,self.value,self.trace,self.writes

    def bindings(self,formals,indices):
        for flags in product((False,True),repeat=len(indices)):
            yield {formals[i]:flag for i,flag in zip(indices,flags,strict=True)}

    def helpers(self):
        return [dict(call=_at(f,c),target=_at(t,unit)) for f,c,t,unit in self.events]


def explore(view,file,site,lang,contract):
    need(lang in LANGUAGES,"unsupported value flow language")
    layout = contract.get("layout")
    need(layout=={"java":"java-collections","go":"go-composite"}.get(lang),"expected matching flow layout")
    try:
        run = Run(view,file,site,lang,contract)
        for reached,value,trace,writes in run.rows():
            yield run,reached,value,trace,writes
    except IndexLimit:
        raise Exhausted("direct helper index limit exceeded") from None
    except Unresolved as exc:
        raise Unsupported(str(exc)) from None
