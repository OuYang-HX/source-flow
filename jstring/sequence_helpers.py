"""Lower direct local calls to the existing, bounded sequence-cell operations."""
from dataclasses import dataclass

from . import handle_syntax, sequence_cells as cells, sequence_managed as managed, sequence_native as native
from .arguments import _at
from .decision_errors import Exhausted, Unsupported
from .direct_calls import IndexLimit, Unresolved
from .event_order import _Unknown
from .model import children
from .sequence_signatures import signature
from .sequence_state import _NATIVE, _check_size, _render, _require

NOTE = "unique direct local helper bodies with explicit array, pointer, mutable borrow or copy arguments"


@dataclass(frozen=True, slots=True)
class Array:
    node: object
    storage: str
    size: int
    mutable: bool
    borrowed: bool = False


def _limit(condition):
    if not condition:
        raise Exhausted("sequence call expansion limit exceeded")


def _integer(lang,node,env):
    if node.type=="identifier":
        node = env.get(node.text)
        _require(node is not None and not isinstance(node,Array),"expected an integer parameter")
    literal = dict(java="decimal_integer_literal",python="integer",rust="integer_literal",
                   c="number_literal",cpp="number_literal",go="int_literal").get(lang,"number")
    _require(node.type==literal,"expected a decimal sequence operand")
    cells._number(node)
    return node


def subscript(lang,node):
    if lang=="cpp":
        _require(node.type=="subscript_expression")
        name,args = managed._shape(node,"identifier","subscript_argument_list")
        _,index,_ = managed._shape(args,"[","*","]")
    else:
        kind = dict(java="array_access",go="index_expression",rust="index_expression",
                    python="subscript").get(lang,"subscript_expression")
        _require(node.type==kind,"expected an indexed sequence operand")
        name,_,index,_ = managed._shape(node,"identifier","[","*","]")
    return name,index


def _slot(lang,node,env,*,write=False):
    name,index = subscript(lang,node)
    ref = env.get(name.text)
    _require(isinstance(ref,Array) and (not write or ref.mutable),"unknown or immutable array")
    return ref.node,_integer(lang,index,env)


def _effect(lang,stmt,env):
    if lang=="go":
        _require(stmt.type=="assignment_statement")
        left,_,right = managed._shape(stmt,"expression_list","=","expression_list")
        lhs,rhs = native._single(left),native._single(right)
    else:
        _require(stmt.type=="expression_statement","expected one assignment or direct helper")
        op = "assignment" if lang=="python" else "assignment_expression"
        expr = managed._shape(stmt,op,*managed._terminator(lang,stmt))[0]
        lhs,_,rhs = managed._shape(expr,"*","=","*")
    name,index = _slot(lang,lhs,env,write=True)
    value = (_slot(lang,rhs,env) if rhs.type in ("index_expression","subscript_expression","array_access","subscript")
             else _integer(lang,rhs,env))
    return "write",stmt,name,index,value


class Expansion:
    def __init__(self,ev,file,unit):
        self.lang,self.file,self.entry = unit.lang,file,unit.node
        self.functions = handle_syntax.module(ev,file,self.lang,self.entry)
        _check_size(ev.root_of(file))
        _require(self.lang!="go" or "int" not in self.functions,"shadowed Go element type")
        self.calls,self.ops = [],[]

    def lower(self,rows,read,one):
        env = {}
        for stmt in rows:
            if self.invoke(stmt,env,(self.entry,)):
                continue
            op = one(stmt)
            if op[0] in ("new","bind"):
                _,_,name = op[:3]
                mutable = self.lang!="rust" or stmt.children[1].type=="mutable_specifier"
                if op[0]=="new":
                    env[name.text] = Array(name,op[3],len(op[5]),mutable)
                else:
                    old = env.get(op[3].text)
                    _require(isinstance(old,Array),"expected a local array binding")
                    env[name.text] = Array(name,old.storage,old.size,mutable)
            self.ops.append(op)
        return (*self.ops,read)

    def bind(self,param,arg,env,site,borrowed):
        explicit = self.lang=="rust" and arg.type=="reference_expression"
        if explicit:
            _,_,arg = managed._shape(arg,"&","mutable_specifier","identifier")
        actual = env.get(arg.text) if arg.type=="identifier" else None
        if not isinstance(actual,Array):
            _require(not explicit and param.mode in ("integer","infer"),"expected an array parameter")
            return _integer(self.lang,arg,env),"integer"
        mode = param.mode if param.mode!="infer" else actual.storage
        _require(param.size is None or param.size==actual.size,"incompatible parameter extent")
        if mode=="borrow":
            _require((explicit or actual.borrowed) and actual.mutable and actual.node not in borrowed,
                     "unproved mutable borrow")
            borrowed.add(actual.node)
            return Array(actual.node,actual.storage,actual.size,True,True),mode
        _require(not explicit and not actual.borrowed,"unsupported reference conversion")
        if mode=="copy":
            _require(actual.storage=="value","expected an array value")
            slot = cells.Parameter(len(self.calls),param.name)
            flag = "infer" if self.lang=="go" else "value"
            self.ops.append(("bind",site,slot,actual.node,flag))
            return Array(slot,"value",actual.size,param.writable),mode
        _require(mode==actual.storage and mode in ("shared","native"),"incompatible array binding")
        return actual,mode

    def invoke(self,stmt,env,stack):
        if stmt.type!="expression_statement":
            return False
        parts = children(stmt)
        if len(parts)!=1 or parts[0].type not in ("call","method_invocation","call_expression"):
            return False
        site, = parts
        name,args = handle_syntax.call(site,self.lang)
        target = self.functions.get(name.decode("ascii"))
        _require(target is not None and name not in env and target not in stack,
                 "unknown, shadowed or recursive sequence helper")
        if self.lang in ("c","cpp"):
            _require(target.end_byte<=site.start_byte,"expected an earlier function declaration")
        _limit(len(stack)<=8 and len(self.calls)<32)
        formals,rows = signature(self.lang,target)
        _require(len(formals)==len(args),"sequence helper arity mismatch")
        local,modes,borrowed = {},[],set()
        for param,arg in zip(formals,args,strict=True):
            bound,mode = self.bind(param,arg,env,site,borrowed)
            local[param.name] = bound
            modes.append(mode)
        self.calls.append(dict(site=_at(self.file,site),target=_at(self.file,target),
                               depth=len(stack),arguments=modes))
        for row in rows:
            if not self.invoke(row,local,(*stack,target)):
                self.ops.append(_effect(self.lang,row,local))
                _limit(len(self.ops)<=64)
        return True


def recover(ev,file,node,unit):
    _require(unit.lang!="sql","local helper calls require procedural syntax")
    parser = native if unit.lang in _NATIVE else managed
    try:
        plan = Expansion(ev,file,unit)
        operations = parser.parse(unit.lang,unit.node,node,expand=plan.lower)
        result = cells.run(unit.lang,operations)
    except IndexLimit as issue:
        raise Exhausted("sequence helper index limit exceeded") from issue
    except (_Unknown,Unresolved) as issue:
        raise Unsupported("unresolved local sequence helper") from issue
    info = _render(file,unit.lang,node,result,None,None)
    info["assumptions"].append(NOTE)
    info["calls"] = plan.calls
    return info
