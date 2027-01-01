"""Identity of a C or C++ integer array at a direct call or pointer return."""
from . import sequence_native as syntax
from .decision_errors import Exhausted, Unsupported
from .handle_syntax import call
from .model import children
from .object_sharing import _bounded, _need, assumptions
from .sequence_cells import _number
from .shape_schema import digest
from .storage_trace import replay
from .structure import position

ASSUMPTIONS = ("ordinary built-in integer arrays and pointers without preprocessing",
               "execution reaches the hand-off with no hidden writes",
               "compare backing storage before the callee runs, not address equality")


def _number_at(lang,node):
    return _number(syntax._number(lang,node))


def _rows(fn,selection):
    root = fn.parent
    _need(root and root.type=="translation_unit" and not root.has_error,"expected a top-level definition")
    _bounded(root.end_byte<=262144 and root.descendant_count<=8192)
    _need(not any(t in root.text for t in (b"#",b"??",b"%:",b"\\")),"unresolved preprocessing")
    result,decl,body = syntax._parts(fn,"function_definition","primitive_type",None,"compound_statement")
    pointer = decl.type=="pointer_declarator"
    if pointer:
        _,decl = syntax._parts(decl,"pointer_declarator","*","function_declarator")
    _need((pointer and result.text==b"int") or
          (selection=="argument" and not pointer and result.text in (b"int",b"void")))
    _,params = syntax._parts(decl,"function_declarator","identifier","parameter_list")
    if params.child_count==3:
        _,param,_ = syntax._parts(params,"parameter_list","(","parameter_declaration",")")
        kind, = syntax._parts(param,"parameter_declaration","primitive_type")
        _need(kind.text==b"void")
    else:
        syntax._parts(params,"parameter_list","(",")")
    return children(body)


class Prefix:
    def __init__(self,lang):
        self.lang = lang
        self.ids = {}

    def ref(self,name,index=None):
        _need(name.type=="identifier" and name.text in self.ids,"expected a known local storage binding")
        return dict(slot=self.ids[name.text],offset=0 if index is None else _number_at(self.lang,index))

    def pointer(self,node):
        if node.type=="identifier":
            return self.ref(node)
        _,element = syntax._parts(node,"pointer_expression","&","subscript_expression")
        return self.ref(*syntax._slot(self.lang,element))

    def argument(self,node):
        if node.type=="number_literal":
            _number_at(self.lang,node)
            return None
        return self.pointer(node)

    def declaration(self,row):
        parts = row.children
        static = parts[0].type=="storage_class_specifier"
        if static:
            _need(parts[0].text==b"static")
            parts = parts[1:]
        _need(len(parts)==3 and parts[0].type=="primitive_type" and parts[0].text==b"int"
              and parts[-1].type==";")
        decl,_,value = syntax._parts(parts[1],"init_declarator",None,"=",None)
        if decl.type=="pointer_declarator":
            _need(not static,"persistent pointer binding")
            _,name = syntax._parts(decl,"pointer_declarator","*","identifier")
            event = {"op":"bind","from":self.pointer(value)}
        else:
            name,_,size,_ = syntax._parts(decl,"array_declarator","identifier","[","number_literal","]")
            n = _number_at(self.lang,size)
            _need(value.type=="initializer_list")
            values = syntax._items(self.lang,value)
            _need(1<=len(values)<=n)
            for item in values:
                _number_at(self.lang,item)
            event = dict(op="allocate",extent=n,duration="static" if static else "automatic")
        _need(name.text not in self.ids,"ambiguous storage definition")
        self.ids[name.text] = slot = len(self.ids)
        return dict(event,at=position(name),slot=slot)

    def step(self,row):
        if row.type=="declaration":
            return self.declaration(row)
        expr,_ = syntax._parts(row,"expression_statement","assignment_expression",";")
        left,_,right = syntax._parts(expr,"assignment_expression",None,"=",None)
        if left.type=="identifier":
            return {"op":"rebind","at":position(left),"slot":self.ref(left)["slot"],
                    "from":self.pointer(right)}
        _number_at(self.lang,right)
        return dict(op="store",at=position(left),**self.ref(*syntax._slot(self.lang,left)))


def describe(fn,node,lang,origin,selection,argument,origin_argument=None,prefix=None):
    if selection=="return":
        _,value,_ = syntax._parts(node,"return_statement","return",None,";")
        args,stmt,pick = [value],node,0
    else:
        stmt,pick = node.parent,argument
        _need(stmt and stmt.type=="expression_statement" and children(stmt)==[node])
        _,args = call(node,lang)
        _need(pick<len(args)<=8,"invalid storage argument position")
    rows = _rows(fn,selection) if prefix is None else (*prefix,stmt)
    _need(stmt in rows,"expected an unconditional hand-off")
    limit = rows.index(stmt)
    _bounded(limit<=128)
    program = Prefix(lang)
    steps = [program.step(row) for row in rows[:limit]]
    operands = [program.argument(expr) for expr in args]
    if origin_argument is None:
        _need(origin.encode() in program.ids,"origin is not a visible array or pointer")
        source = program.ids[origin.encode()]
    else:
        _need(origin_argument<len(operands) and operands[origin_argument] is not None,
              "expected a source array argument")
        source = operands[origin_argument]["slot"]
    trace = dict(steps=steps,origin=source,exposed=pick,arguments=operands)
    scope,site = position(fn),position(node)
    proof = replay(trace,selection,scope,site,origin_argument)
    result = dict(proof,kind="object-sharing",status="solved",complete=True,reasons=[],
                  assumptions=assumptions(ASSUMPTIONS,origin_argument is not None),site=site,selection=selection,scope=scope,
                  value=position(args[pick]),storageTrace=trace)
    if selection=="argument":
        result["argument"] = pick
    if origin_argument is not None:
        result.update(originArgument=origin_argument,argumentCount=len(args),
                      originBinding=proof["origin"],origin=position(args[origin_argument]))
    result["evidenceTag"] = digest(result)
    return result


def verified(f):
    try:
        trace = f["storageTrace"]
        if trace["exposed"]!=f.get("argument",0):
            return False
        proof = replay(trace,f["selection"],f["scope"],f["site"],f.get("originArgument"))
        if "originArgument" in f:
            if f["argumentCount"]!=len(trace["arguments"]):
                return False
            proof["originBinding"] = proof.pop("origin")
        elif "originBinding" in f:
            return False
        return (digest(proof)==digest({k:f[k] for k in proof})
                and f["evidenceTag"]==digest({k:v for k,v in f.items() if k!="evidenceTag"}))
    except (KeyError,TypeError,ValueError,RecursionError,Unsupported,Exhausted):
        return False
