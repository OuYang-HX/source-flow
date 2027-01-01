"""Lower a selected Go or Rust hand-off into ordinary, anonymous storage steps."""
from . import sequence_native as syntax
from .decision_errors import Exhausted, Unsupported
from .fixed_storage import replay
from .handle_syntax import call
from .model import children
from .object_sharing import _bounded, _need, assumptions
from .sequence_cells import _number
from .shape_schema import digest
from .structure import position

ASSUMPTIONS = ("fixed primitive integer arrays, ordinary value copies and explicit references",
               "well-formed owner and call, no other storage effects before the hand-off",
               "compare the named binding and delivered value, before the callee runs")


def go_fixed(fn):
    """Do not reinterpret existing Go slice-only programs."""
    body = fn.child_by_field_name("body")
    if not body or not children(body):
        return False
    statements = children(body)[0]
    if statements.type!="statement_list" or not children(statements):
        return False
    first = children(statements)[0]
    right = first.child_by_field_name("right")
    if first.type!="short_var_declaration" or not right or len(children(right))!=1:
        return False
    literal = children(right)[0]
    hint = literal.child_by_field_name("type")
    return literal.type=="composite_literal" and hint and hint.type=="array_type"


def _result(lang,fn):
    if lang=="rust":
        dtype = fn.child_by_field_name("return_type")
        _need(dtype and dtype.type=="array_type")
        _,base,_,size,_ = syntax._parts(dtype,"array_type","[","primitive_type",";","integer_literal","]")
        _need(base.text==b"i32")
        return ["array",_number(size)]
    dtype = fn.child_by_field_name("result")
    _need(dtype)
    addr = dtype.type=="pointer_type"
    if addr:
        _,dtype = syntax._parts(dtype,"pointer_type","*","array_type")
    _,size,_,base = syntax._parts(dtype,"array_type","[","int_literal","]","type_identifier")
    _need(base.text==b"int")
    return ["pointer" if addr else "array",_number(size)]


def _body(lang,fn):
    rust = lang=="rust"
    _need(fn.type==("function_item" if rust else "function_declaration")
          and fn.parent and fn.parent.type=="source_file" and not fn.has_error)
    params = fn.child_by_field_name("parameters")
    _need(params and not children(params) and fn.child_by_field_name("name").text!=b"int")
    syntax._parts(params,"parameters" if rust else "parameter_list","(",")")
    body = fn.child_by_field_name("body")
    _need(body and body.type=="block")
    if rust:
        _need(fn.children[0].type=="fn")
        return children(body)
    _need(len(children(body))==1 and children(body)[0].type=="statement_list")
    return children(children(body)[0])


def _observe(lang,node,fn,selection,argument):
    if selection=="argument":
        stmt = node.parent
        _need(stmt and stmt.type=="expression_statement" and children(stmt)==[node])
        _,args = call(node,lang)
        _need(argument<len(args)<=8)
        return stmt,args,None
    if lang=="rust":
        stmt = node.parent if node.type=="return_expression" else node
        value,_ = syntax._parts(stmt,"expression_statement","return_expression",";")
        _,expr = syntax._parts(value,"return_expression","return",None)
    else:
        stmt = node
        _,ret = syntax._parts(stmt,"return_statement","return","expression_list")
        expr = syntax._single(ret)
    return stmt,[expr],_result(lang,fn)


class Lower:
    def __init__(self,lang):
        self.lang = lang
        self.ids = {}

    def slot(self,node):
        _need(node.type=="identifier" and node.text in self.ids,"unresolved array binding")
        return self.ids[node.text]

    def operand(self,node):
        mode = "plain"
        if self.lang=="go" and node.type=="unary_expression":
            _,node = syntax._parts(node,"unary_expression","&","identifier")
            mode = "pointer"
        elif self.lang=="go" and node.type=="slice_expression":
            node,_,_,_ = syntax._parts(node,"slice_expression","identifier","[",":","]")
            mode = "view"
        elif self.lang=="rust" and node.type=="reference_expression":
            if node.child_count==3:
                _,_,node = syntax._parts(node,"reference_expression","&","mutable_specifier","identifier")
                mode = "exclusive"
            else:
                _,node = syntax._parts(node,"reference_expression","&","identifier")
                mode = "shared"
        return dict(slot=self.slot(node),mode=mode)

    def arg(self,node):
        if node.type==("integer_literal" if self.lang=="rust" else "int_literal"):
            _number(node)
            source = None
        else:
            source = self.operand(node)
        return dict(at=position(node),source=source)

    def declare(self,row):
        rust = self.lang=="rust"
        if rust:
            mutable = row.child_count==6
            fields = ("mutable_specifier",) if mutable else ()
            parts = syntax._parts(row,"let_declaration","let",*fields,"identifier","=",None,";")
            name,value = parts[-4],parts[-2]
        else:
            left,_,right = syntax._parts(row,"short_var_declaration","expression_list",":=","expression_list")
            name,value = syntax._single(left),syntax._single(right)
            mutable = True
        _need(name.type=="identifier" and name.text not in self.ids and name.text not in (b"_",b"int"))
        if value.type==("array_expression" if rust else "composite_literal"):
            decl = syntax._rust(row,set()) if rust else syntax._go(row)
            _need(decl[3]=="value")
            size,items = decl[4:]
            n = len(items) if size is None else _number(size)
            _need(0<len(items)<=n)
            for operand in items:
                _number(operand)
            event = dict(op="array",extent=n)
        else:
            event = dict(op="bind",source=self.operand(value))
        self.ids[name.text] = slot = len(self.ids)
        return dict(event,at=position(name),slot=slot,mutable=mutable)

    def step(self,row):
        if row.type in ("let_declaration","short_var_declaration"):
            return self.declare(row)
        if self.lang=="go":
            a,_,b = syntax._parts(row,"assignment_statement","expression_list","=","expression_list")
            left,right = syntax._single(a),syntax._single(b)
        else:
            expr,_ = syntax._parts(row,"expression_statement","assignment_expression",";")
            left,_,right = syntax._parts(expr,"assignment_expression",None,"=",None)
        if left.type=="identifier":
            return dict(op="assign",at=position(left),slot=self.slot(left),source=self.operand(right))
        name,index = syntax._slot(self.lang,left)
        _number(syntax._number(self.lang,right))
        return dict(op="write",at=position(left),slot=self.slot(name),index=_number(index))


def describe(fn,node,lang,origin,selection,argument,other,prefix=None):
    stmt,args,result = _observe(lang,node,fn,selection,argument)
    rows = _body(lang,fn) if prefix is None else (*prefix,stmt)
    _need(stmt in rows,"expected a direct array hand-off")
    limit = rows.index(stmt)
    _bounded(limit<=128)
    lower = Lower(lang)
    steps = [lower.step(row) for row in rows[:limit]]
    if origin is not None:
        _need(origin.encode() in lower.ids,"missing local array")
    trace = dict(steps=steps,origin=lower.ids[origin.encode()] if origin is not None else None,
                 arguments=[lower.arg(a) for a in args],result=result)
    scope,site = position(fn),position(node)
    proof = replay(lang,trace,scope,site,selection,argument,other)
    answer = dict(proof,kind="object-sharing",status="solved",complete=True,reasons=[],
                  assumptions=assumptions(ASSUMPTIONS,other is not None),scope=scope,site=site,
                  selection=selection,storageTrace=trace)
    if selection=="argument":
        answer["argument"] = argument
    if other is not None:
        answer.update(originArgument=other,argumentCount=len(args))
    answer["evidenceTag"] = digest(answer)
    return answer


def verified(f,lang):
    try:
        trace = f["storageTrace"]
        proof = replay(lang,trace,f["scope"],f["site"],f["selection"],f.get("argument"),f.get("originArgument"))
        if "originArgument" in f and f["argumentCount"]!=len(trace["arguments"]):
            return False
        return (digest(proof)==digest({k:f[k] for k in proof})
                and f["evidenceTag"]==digest({k:v for k,v in f.items() if k!="evidenceTag"}))
    except (KeyError,TypeError,ValueError,RecursionError,Unsupported,Exhausted):
        return False
