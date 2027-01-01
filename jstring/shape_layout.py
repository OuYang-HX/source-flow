"""Explicit source representations for the same bounded JSON data model."""
from __future__ import annotations

from .direct_calls import arguments, Unresolved
from .predicates import parts
from .shape_schema import DEPTH, WIDTH, digest, limit, need
from .shape_source import _NAME, _entries, _number

LAYOUTS = {"java-collections":("java",),"go-composite":("go",),"sqlite-json":("sql",),
           "counted":("c","cpp"),"pairs":("rust",)}
ASSUMPTIONS = {
    "java-collections":"standard Java collection classes, ordinary mutators and no hidden writes",
    "go-composite":"ordinary Go []any and map[string]any storage with unshadowed built-ins",
    "sqlite-json":"SQLite JSON functions, logical JSON value of the direct argument before conversion to SQL text",
    "counted":"declared pure value constructors with counted positional entries and copyable values",
    "pairs":"declared pure value constructors with array entries and copyable values",
}
_ROLES = {"object","array","string","integer","boolean","null"}


def options(obj):
    from .contracts import _require, _shape
    layout = obj.get("layout")
    _require(type(layout) is str and layout in LAYOUTS,"unknown value layout")
    result = dict(layout=layout)
    if layout in ("counted","pairs"):
        _shape(obj,"index","schema","layout","constructors")
        names = obj["constructors"]
        _require(type(names) is dict and names.keys()==_ROLES and
                 all(type(n) is str and 0<len(n)<=64 and n.isascii() and n.isidentifier()
                     for n in names.values()) and len(set(names.values()))==len(_ROLES),
                 "expected six distinct plain constructor names")
        result["constructors"] = names.copy()
    else:
        _shape(obj,"index","schema","layout")
    return result


def name(n):
    need(n and n.type=="identifier" and n.end_byte-n.start_byte<=128 and _NAME.fullmatch(n.text),
         "expected a single local name")
    return n.text.decode()


def literal_text(n):
    need(n.type in ("string_literal","interpreted_string_literal"),"expected a string literal")
    raw = n.text
    need(len(raw)>=2 and raw[:1]==raw[-1:]==b'"' and b'"' not in raw[1:-1]
         and b"\\" not in raw and b"\0" not in raw and b"\n" not in raw,"unsupported string spelling")
    return raw[1:-1].decode()


def positional(n,lang):
    try:
        return arguments(n,lang)
    except Unresolved:
        need(False,"expected fixed positional arguments")


def prefix(stmt):
    """Only direct earlier siblings in the same block. Bound width and bytes."""
    result = []
    prev = stmt.prev_named_sibling
    while prev:
        limit(len(result)<128 and stmt.start_byte-prev.start_byte<=65536)
        if not prev.is_extra:
            need(not prev.has_error,"invalid statement in local value history")
            result.append(prev)
        prev = prev.prev_named_sibling
    return reversed(result)


class Locals:
    def __init__(self,lang,contract):
        self.lang = lang
        self.contract = contract
        self.values = {}
        self.left = 2048
        self.writes = 0

    def spend(self,depth):
        self.left -= 1
        limit(depth<=DEPTH and self.left>=0)

    def define(self,key,value):
        need(key not in self.values,"duplicate local declaration")
        self.values[key] = value

    def local(self,node):
        key = name(node)
        need(key in self.values,"unresolved local input")
        return self.values[key]

    def read(self,node,index):
        need(node.parent and node.parent.type in ("expression_statement","return_statement")
             and node.parent.parent and node.parent.parent.type in ("block","statement_list","compound_statement"),
             "expected a direct call statement in a block")
        if self.lang=="java":
            need(node.child_by_field_name("object") is None,"expected a direct method invocation")
        else:
            name(node.child_by_field_name("function"))
        args = positional(node,self.lang)
        need(index<len(args)<=8,"missing or excessive arguments")
        for stmt in prefix(node.parent):
            self.statement(stmt)
        values = [self.value(x,0) for x in args]
        return args[index],values[index]


class Constructors(Locals):
    def __init__(self,lang,contract):
        super().__init__(lang,contract)
        self.roles = {v:k for k,v in contract["constructors"].items()}

    def statement(self,stmt):
        seq = parts(stmt)
        if self.lang=="rust":
            need(stmt.type=="let_declaration" and len(seq)==5 and seq[0].type=="let"
                 and seq[2].type=="=" and seq[4].type==";","expected simple let binding")
            target,rhs = seq[1],seq[3]
        else:
            need(stmt.type=="declaration" and len(seq)==3 and seq[0].type in ("type_identifier","placeholder_type_specifier")
                 and seq[1].type=="init_declarator" and seq[2].type==";","expected one initialized local")
            decl = parts(seq[1])
            need(len(decl)==3 and decl[1].type=="=")
            target,rhs = decl[0],decl[2]
        self.define(name(target),self.value(rhs,0))

    def value(self,node,depth):
        self.spend(depth)
        if node.type=="identifier":
            return self.local(node)
        args = positional(node,self.lang)
        fn = name(node.child_by_field_name("function"))
        need(fn in self.roles and fn not in self.values,"unknown constructor")
        role = self.roles[fn]
        if role=="null":
            need(not args)
            return None
        if role in ("integer","string","boolean"):
            need(len(args)==1)
            if role=="string":
                return literal_text(args[0])
            if role=="boolean":
                tokens = (b"false",b"true") if self.lang=="rust" else (b"0",b"1")
                need(args[0].text in tokens)
                return args[0].text==tokens[1]
            v = _number(args[0].text)
            need(type(v) is int and -32767<=v<=32767)
            return v
        if self.lang=="rust":
            need(len(args)==1 and args[0].type=="array_expression")
            items = _entries(args[0])
            if role=="array":
                return [self.value(v,depth+1) for v in items]
            pairs = []
            for n in items:
                need(n.type=="tuple_expression")
                pair = _entries(n)
                need(len(pair)==2)
                pairs.append(pair)
        else:
            need(args and args[0].type=="number_literal" and args[0].text.isdigit())
            count = _number(args[0].text)
            need(len(args)-1==count*(2 if role=="object" else 1),"inconsistent entry count")
            if role=="array":
                return [self.value(v,depth+1) for v in args[1:]]
            pairs = zip(args[1::2],args[2::2])
        result = {}
        for key,v in pairs:
            k = literal_text(key)
            need(k not in result,"duplicate field")
            result[k] = self.value(v,depth+1)
        return result


def read(node,lang,index,contract):
    layout = contract["layout"]
    need(lang in LAYOUTS[layout],"layout does not apply to this grammar")
    need(node and not node.has_error,"expected a complete call")
    limit(node.end_byte-node.start_byte<=65536)
    if lang in ("c","cpp","rust"):
        reader = Constructors(lang,contract)
    else:
        from .shape_collections import Java, Go, SQLite
        reader = {"java":Java,"go":Go,"sql":SQLite}[lang](lang,contract)
    arg,value = reader.read(node,index)
    evidence = dict(layout=layout,layoutTag=digest([layout,contract.get("constructors")]),
                    bindings=len(reader.values),writes=reader.writes)
    return arg,value,evidence


def evidence(f,lang):
    layout = f.get("layout")
    need(type(layout) is str and lang in LAYOUTS.get(layout,()))
    tag = f.get("layoutTag")
    need(type(tag) is str and len(tag)==64 and all(c in "0123456789abcdef" for c in tag))
    if layout not in ("counted","pairs"):
        need(tag==digest([layout,None]))
    bindings,writes = f.get("bindings"),f.get("writes")
    need(type(bindings) is int and type(writes) is int and
         0<=bindings<=128 and 0<=writes<=128-bindings)
    need(lang not in ("c","cpp","rust","sql") or writes==0)
    need(lang!="sql" or bindings==0)
    return dict(layout=layout,layoutTag=tag,bindings=bindings,writes=writes)
