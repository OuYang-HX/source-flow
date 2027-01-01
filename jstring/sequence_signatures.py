"""Declaration shapes admitted by the local sequence-call expansion."""
from dataclasses import dataclass

from . import sequence_cells as cells
from .model import children
from .sequence_managed import _TYPED, _annotation, _shape
from .sequence_state import _require


@dataclass(frozen=True, slots=True)
class Formal:
    name: bytes
    mode: str
    size: int | None = None
    writable: bool = True


def _tokens(node):
    if not node.children:
        return (node.text,)
    return tuple(t for child in node.children for t in _tokens(child))


def _parameter(lang,node):
    if lang in ("javascript","python"):
        _require(node.type=="identifier","expected a plain array or integer parameter")
        return Formal(node.text,"infer")
    if lang in _TYPED:
        name,ann = _shape(node,"identifier","type_annotation")
        array = ann.children[-1].type=="array_type"
        _annotation(ann,array)
        return Formal(name.text,"shared" if array else "integer")
    if lang in ("c","cpp"):
        typ,decl = _shape(node,"primitive_type","*")
        _require(typ.text==b"int")
        if decl.type=="pointer_declarator":
            _,name = _shape(decl,"*","identifier")
            _require(decl.children[0].type=="*")
            return Formal(name.text,"native")
        if decl.type=="array_declarator":
            name,_,_ = _shape(decl,"identifier","[","]")
            return Formal(name.text,"native")
        _require(decl.type=="identifier")
        return Formal(decl.text,"integer")
    if lang=="java":
        typ,name = _shape(node,"*","identifier")
        parts = _tokens(typ)
        _require(parts in ((b"int",),(b"int",b"[",b"]")))
        return Formal(name.text,"shared" if len(parts)==3 else "integer")
    if lang=="go":
        name,hint = _shape(node,"identifier","*")
        parts = _tokens(hint)
        if parts==(b"int",):
            return Formal(name.text,"integer")
        if parts==(b"[",b"]",b"int"):
            return Formal(name.text,"shared")
        _,size,_,item = _shape(hint,"[","int_literal","]","type_identifier")
        _require(item.text==b"int")
        return Formal(name.text,"copy",cells._number(size))
    _require(lang=="rust")
    mutable = node.children[0].type=="mutable_specifier"
    prefix = ("mutable_specifier",) if mutable else ()
    name,_,hint = _shape(node,*prefix,"identifier",":","*")[-3:]
    if hint.type=="primitive_type" and hint.text in (b"i32",b"usize"):
        return Formal(name.text,"integer")
    borrowed = hint.type=="reference_type"
    if borrowed:
        _,_,hint = _shape(hint,"&","mutable_specifier","array_type")
    _,item,_,size,_ = _shape(hint,"[","primitive_type",";","integer_literal","]")
    _require(item.text==b"i32")
    return Formal(name.text,"borrow" if borrowed else "copy",cells._number(size),borrowed or mutable)


def signature(lang,fn):
    if lang in ("c","cpp"):
        kind,decl,body = _shape(fn,"primitive_type","function_declarator","compound_statement")
        _require(kind.text==b"void")
        _,params = _shape(decl,"identifier","parameter_list")
    elif lang=="java":
        mods,_,_,params,body = _shape(fn,"modifiers","void_type","identifier","formal_parameters","block")
        _require(_tokens(mods) in ((b"static",),(b"public",b"static"),(b"private",b"static")))
    elif lang=="python":
        _,_,params,_,body = _shape(fn,"def","identifier","parameters",":","block")
    elif lang=="go":
        _,_,params,body = _shape(fn,"func","identifier","parameter_list","block")
    elif lang=="rust":
        _,_,params,body = _shape(fn,"fn","identifier","parameters","block")
    else:
        ann = ("type_annotation",) if lang in _TYPED and fn.child_count==5 else ()
        tokens = _shape(fn,"function","identifier","formal_parameters",*ann,"statement_block")
        if ann:
            _require(_tokens(tokens[3])==(b":",b"void"))
        params,body = tokens[2],tokens[-1]
    nodes = children(params)
    _require(1<=len(nodes)<=8 and params.child_count==2*len(nodes)+1
             and all(n.descendant_count<=36 for n in nodes),"expected up to eight simple parameters")
    formals = tuple(_parameter(lang,n) for n in nodes)
    _require(len({p.name for p in formals})==len(formals),"duplicate sequence parameter")
    if lang=="go":
        _,body,_ = _shape(body,"{","statement_list","}")
    return formals,children(body)
