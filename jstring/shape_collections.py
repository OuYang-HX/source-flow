"""Small ordinary Java and Go collection heaps and SQLite JSON expressions."""
from __future__ import annotations

import re

from .predicates import parts
from .shape_layout import Locals, literal_text, name, positional
from .shape_schema import WIDTH, limit, need
from .shape_source import _entries, _number


def _one(node):
    seq = parts(node)
    need(len(seq)==1)
    return seq[0]


def _indexed(collection,key):
    if type(collection) is dict:
        need(type(key) is str)
        return collection.get(key)
    need(type(collection) is list and type(key) is int and 0<=key<len(collection),"invalid collection access")
    return collection[key]


def _set(collection,key,value):
    _indexed(collection,key)
    collection[key] = value
    limit(len(collection)<=WIDTH)


def _store(reader,stmt,target,key,value):
    _set(target,key,value)
    if type(target) is dict and hasattr(reader,"key_observer"):
        reader.key_observer(reader.frame.file,stmt,target,key)


def _put(mapping,key,value):
    need(type(key) is str and key not in mapping,"duplicate or non-text key")
    mapping[key] = value


def _int(node):
    v = _number(node.text)
    need(type(v) is int and -(2**31)<=v<2**31,"expected a portable integer")
    return v


def _type(node):
    need(node is not None)
    return re.sub(rb"\s+",b"",node.text).decode()


class Java(Locals):
    def __init__(self,lang,contract):
        super().__init__(lang,contract)
        self.mutable = {}

    def statement(self,stmt):
        if stmt.type=="local_variable_declaration":
            seq = parts(stmt)
            if seq and seq[0].type=="modifiers":
                need(seq[0].text==b"final")
                seq = seq[1:]
            need(len(seq)==3 and seq[1].type=="variable_declarator")
            declared = _type(seq[0])
            need(re.fullmatch(r"(?:var|Object|String|int|boolean|(?:java\.util\.)?(?:(?:LinkedHashMap|HashMap|Map)<String,Object>|(?:ArrayList|List)<Object>))",declared),
                 "unsupported local type")
            decl = parts(seq[1])
            need(len(decl)==3 and decl[1].type=="=")
            self.define(name(decl[0]),self.value(decl[2],0))
            return
        need(stmt.type=="expression_statement","control flow or other effect in collection history")
        seq = parts(stmt)
        need(len(seq)==2 and seq[1].type==";")
        n = seq[0]
        self.writes += 1
        if n.type=="assignment_expression":
            seq = parts(n)
            need(len(seq)==3 and seq[1].type=="=")
            key = name(seq[0])
            need(key in self.values)
            self.values[key] = self.value(seq[2],0)
            return
        need(n.type=="method_invocation")
        target = self.local(n.child_by_field_name("object"))
        need(id(target) in self.mutable,"unknown or immutable receiver")
        op = name(n.child_by_field_name("name"))
        args = [self.value(v,0) for v in positional(n,self.lang)]
        if op=="clear" and not args:
            need(not hasattr(self,"key_observer"),"bulk removal is not a single key write")
            target.clear()
        elif type(target) is dict and op=="put" and len(args)==2:
            _store(self,stmt,target,*args)
        elif type(target) is list and op=="add" and len(args)==1:
            target.append(args[0])
        elif type(target) is list and op=="set" and len(args)==2:
            _set(target,*args)
        else:
            need(False,"unsupported collection operation")
        limit(len(target)<=WIDTH)

    def _create(self,node):
        seq = parts(node)
        need(len(seq)==3 and seq[0].type=="new" and seq[-1].type=="argument_list" and not _entries(seq[-1]))
        cls = _type(seq[1]).removeprefix("java.util.")
        if re.fullmatch(r"(?:LinkedHashMap|HashMap)<(?:String,Object)?>",cls):
            v = {}
        else:
            need(cls in ("ArrayList<>","ArrayList<Object>"),"unknown collection constructor")
            v = []
        # Retain all allocated objects so an id cannot be reused after a rebind.
        self.mutable[id(v)] = v
        return v

    def _call(self,node,depth):
        obj = node.child_by_field_name("object")
        method = name(node.child_by_field_name("name"))
        need(obj and obj.type in ("identifier","field_access"))
        fn = obj.text.decode().removeprefix("java.util.")+"."+method
        args = [self.value(v,depth+1) for v in positional(node,self.lang)]
        if method=="get" and len(args)==1:
            return _indexed(self.local(obj),args[0])
        need(obj.text.decode().split(".")[0] not in self.values,"shadowed collection class")
        if fn in ("Map.of","List.of"):
            need(all(v is not None for v in args),"null in a non-null collection factory")
            if fn=="List.of":
                return args
            need(len(args)<=20 and len(args)%2==0)
            result = {}
            for k,v in zip(args[::2],args[1::2]):
                _put(result,k,v)
            return result
        if fn=="Collections.singletonMap" and len(args)==2 and type(args[0]) is str:
            return {args[0]:args[1]}
        if fn=="Collections.singletonList" and len(args)==1:
            return args
        need(False,"unknown collection method")

    def value(self,node,depth):
        self.spend(depth)
        if node.type=="identifier":
            return self.local(node)
        if node.type=="string_literal":
            return literal_text(node)
        if node.type=="null_literal":
            return None
        if node.type in ("true","false"):
            return node.type=="true"
        if node.type in ("decimal_integer_literal","unary_expression"):
            return _int(node)
        if node.type=="object_creation_expression":
            return self._create(node)
        if node.type=="method_invocation":
            return self._call(node,depth)
        need(False,"unknown Java collection value")


class Go(Locals):
    def statement(self,stmt):
        seq = parts(stmt)
        if stmt.type=="var_declaration":
            need(len(seq)==2 and seq[1].type=="var_spec")
            spec = parts(seq[1])
            need(len(spec)==4 and _type(spec[1]) in ("any","interface{}") and spec[2].type=="=")
            self.define(name(spec[0]),self.value(_one(spec[3]),0))
            return
        need(stmt.type in ("short_var_declaration","assignment_statement")
             and len(seq)==3 and seq[1].type in (":=","="),"unknown Go write")
        lhs,rhs = _one(seq[0]),self.value(_one(seq[2]),0)
        if seq[1].type==":=":
            self.define(name(lhs),rhs)
            return
        self.writes += 1
        if lhs.type=="identifier":
            k = name(lhs)
            need(k in self.values)
            self.values[k] = rhs
        else:
            need(lhs.type=="index_expression")
            access = parts(lhs)
            need(len(access)==4)
            _store(self,stmt,self.local(access[0]),self.value(access[2],0),rhs)

    def value(self,node,depth):
        self.spend(depth)
        if node.type=="identifier":
            return self.local(node)
        if node.type=="nil":
            return None
        if node.type in ("true","false"):
            return node.type=="true"
        if node.type=="interpreted_string_literal":
            return literal_text(node)
        if node.type in ("int_literal","unary_expression"):
            return _int(node)
        if node.type=="index_expression":
            access = parts(node)
            need(len(access)==4)
            return _indexed(self.value(access[0],depth+1),self.value(access[2],depth+1))
        need(node.type=="composite_literal","unsupported Go value")
        seq = parts(node)
        need(len(seq)==2 and seq[1].type=="literal_value")
        ty = _type(seq[0])
        items = _entries(seq[1])
        if ty in ("[]any","[]interface{}"):
            need(all(n.type=="literal_element" for n in items))
            return [self.value(_one(n),depth+1) for n in items]
        need(ty in ("map[string]any","map[string]interface{}"),"expected plain string map or slice")
        out = {}
        for n in items:
            entry = parts(n)
            need(n.type=="keyed_element" and len(entry)==3 and entry[1].type==":")
            k = self.value(_one(entry[0]),depth+1)
            _put(out,k,self.value(_one(entry[2]),depth+1))
        return out


def _sql_call(node):
    need(node.type=="invocation")
    limit(node.child_count<=WIDTH*2+4)
    seq = parts(node)
    need(len(seq)>=3 and seq[0].type=="object_reference" and seq[1].type=="(" and seq[-1].type==")")
    fn = name(_one(seq[0])).lower()
    inner = seq[2:-1]
    need(not inner or len(inner)%2 and all(t.type=="," for t in inner[1::2])
         and all(t.type=="term" for t in inner[::2]),"expected plain SQL terms")
    return fn,[_one(t) for t in inner[::2]]


class SQLite(Locals):
    def read(self,node,index):
        _,args = _sql_call(node)
        need(index<len(args)<=8)
        arg = args[index]
        need(arg.type=="invocation","expected a direct JSON constructor")
        return arg,self.value(arg,0)

    def value(self,node,depth):
        self.spend(depth)
        if node.type=="literal":
            raw = node.text
            if raw.lower()==b"null":
                return None
            if re.fullmatch(rb"'(?:[^']|'')*'",raw):
                need(b"\0" not in raw)
                return raw[1:-1].replace(b"''",b"'").decode()
            return _int(node)
        fn,args = _sql_call(node)
        values = [self.value(x,depth+1) for x in args]
        if fn=="json" and len(values)==1 and values[0] in ("true","false","null"):
            return {"true":True,"false":False,"null":None}[values[0]]
        if fn=="json_array":
            return values
        need(fn=="json_object" and len(values)%2==0,"unknown SQL JSON operation")
        result = {}
        for k,v in zip(values[::2],values[1::2]):
            _put(result,k,v)
        return result
