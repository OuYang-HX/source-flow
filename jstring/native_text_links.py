"""Cross-unit declarations for borrowing, forwarding and returning read-only text."""
from .direct_calls import parameters
from .handle_syntax import call
from .model import children
from .name_checks import _name
from .native_text_plan import _const_char, _parts, _pointer, _shape
from .range_c_links import Book as CBook
from .range_program import limit, need


NOTE = "immutable text borrowing, direct visible declarations, no casts, pointer writes or hidden conversions"


class CText(CBook):
    @staticmethod
    def signature(row):
        definition = row.type=="function_definition"
        need(definition or row.type=="declaration","expected a plain function declaration")
        items = _parts(row)
        internal = bool(items and items[0].type=="storage_class_specifier" and items[0].text==b"static")
        if internal:
            items = items[1:]
        need(len(items) in (3,4) and items[-1].type==("compound_statement" if definition else ";"))
        if len(items)==4:
            _const_char(*items[:2])
            need(items[2].type=="pointer_declarator")
            _,head = _shape(items[2],"*","function_declarator")
            result = b"text"
        else:
            need(items[0].type=="primitive_type" and items[0].text==b"void")
            head,result = items[1],b"void"
        need(head.type=="function_declarator")
        fn,group = _shape(head,"identifier","parameter_list")
        name = _name(fn)
        args = children(group)
        limit(len(args)<=8)
        parts = _parts(group)
        if (not args and len(parts)==2) or (len(args)==1 and len(parts)==3 and args[0].text==b"void"):
            need(definition or args,"expected explicit arity in a prototype")
            return name,internal,(result,0)
        need(args and len(parts)==2*len(args)+1 and parts[1:-1:2]==args
             and all(op.type=="," for op in parts[2:-1:2]),"expected a fixed arity")
        labels = set()
        for param in args:
            need(param.type=="parameter_declaration")
            qual,kind,ptr = _shape(param,"type_qualifier","primitive_type",None)
            _const_char(qual,kind)
            if not definition and ptr.type=="abstract_pointer_declarator":
                _shape(ptr,"*")
                continue
            key = _pointer(ptr).text
            need(key not in labels,"duplicate text formal")
            labels.add(key)
        if definition:
            need(len(parameters(row,"c"))==len(args))
        return name,internal,(result,len(args))

    def lookup(self,owner,node,ids):
        name,args = call(node,self.lang)
        scope = self.visible[self.file_of(owner)]
        need(name in scope and name not in ids,"missing or shadowed text declaration")
        key,offset = scope[name]
        result,count = self.types[key]
        need(offset<node.start_byte and count==len(args),"missing prior declaration or wrong arity")
        return key,name,args,result

    def resolve(self,owner,node,ids,*,procedure=False):
        key,name,args,result = self.lookup(owner,node,ids)
        need(key in self.bodies and (procedure or result==b"text"),"missing or invalid text helper")
        return self.bodies[key],name,args


def names(links,owner):
    book = links.index.book
    file = book.file_of(owner)
    if links.index.lang=="rust":
        return set(book.scopes[file]) | ({name for name,_ in book.exports} if file==book.root else set())
    return set(book.visible[file])


def invocation(query,unit,node,slots,*,observe=False):
    """Only a C/C++ observation can stop at a declaration instead of a body."""
    from .native_origins import _header
    book = query.text_links.index.book
    if observe and unit.lang!="rust":
        key,name,args,result = book.lookup(unit.node,node,slots)
        need(name!=_header(unit.node,unit.lang,linked=True)[0].text and result==b"void"
             and (key[0] is None or key in book.bodies),"expected a visible text observer")
    else:
        fn,_,args = book.resolve(unit.node,node,slots)
        need(fn!=unit.node,"recursive text call")
        _,params,_,returns = _header(fn,unit.lang,linked=True)
        need(len(params)==len(args) and returns!=observe,"unexpected result type or text call arity")
    limit(len(args)<=8)
    return args
