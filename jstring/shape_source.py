"""Read only the closed data needed at one selected call, without executing it."""
from __future__ import annotations

import json
import math
import re

from .direct_calls import arguments, Unresolved
from .predicates import parts
from .shape_schema import DEPTH, NODES, WIDTH, limit, need

LANGUAGES = ("javascript","typescript","tsx","arkts","python")
_DECIMAL = re.compile(rb"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][-+]?[0-9]+)?")
_NAME = re.compile(rb"[a-zA-Z_][a-zA-Z_0-9]*")


def _string(node):
    raw = node.text
    limit(len(raw)<=65536)
    need(len(raw)>=2 and raw[:1]==raw[-1:] and raw[:1] in (b'"',b"'")
         and not raw.startswith((b"'''",b'"""')),"expected a plain string")
    if b"\\" not in raw:
        need(raw[:1] not in raw[1:-1])
        return raw[1:-1].decode()
    # Only the common escape subset. Python preserves \/ and surrogate
    # escapes do not necessarily decode to the same number of scalars.
    need(raw[:1]==b'"' and b"\\/" not in raw and not re.search(rb"\\u[dD][89a-fA-F]",raw),
         "unsupported string escape")
    try:
        value = json.loads(raw)
    except (ValueError,RecursionError):
        need(False,"unsupported string escape")
    need(type(value) is str)
    return value


def _key(node):
    if node.type=="string":
        return _string(node)
    need(node.type=="property_identifier" and _NAME.fullmatch(node.text),"expected a plain field")
    return node.text.decode()


def _number(raw):
    need(len(raw)<=80 and _DECIMAL.fullmatch(raw),"expected a decimal literal")
    value = float(raw)
    need(math.isfinite(value) and abs(value)<2**53,"number outside common range")
    if value.is_integer():
        # Decimal-to-binary rounding may erase a fractional part.
        from decimal import Decimal, InvalidOperation
        try:
            need(Decimal(raw.decode())==value,"rounded numeric literal")
        except InvalidOperation:
            need(False,"unsupported numeric literal")
        return int(value)
    return value


def _entries(node):
    limit(node.child_count<=3*WIDTH+2)
    seq = parts(node)[1:-1]
    if seq and seq[-1].type==",":
        seq.pop()
    need(not seq or len(seq)%2 and all(x.type=="," for x in seq[1::2])
         and all(x.is_named for x in seq[::2]), "sparse or computed collection")
    limit(len(seq)<=2*WIDTH)
    return seq[::2]


def _definition(stmt,python):
    limit(stmt.child_count<=32 and stmt.end_byte-stmt.start_byte<=65536)
    if python:
        rows = parts(stmt)
        need(stmt.type=="expression_statement" and len(rows)==1 and rows[0].type=="assignment",
             "intervening statement may affect value")
        decl = rows[0]
    else:
        rows = parts(stmt)
        need(stmt.type=="lexical_declaration" and len(rows) in (2,3) and rows[0].type=="const"
             and rows[1].type=="variable_declarator","intervening statement may affect value")
        decl = rows[1]
    limit(decl.child_count<=16)
    seq = parts(decl)
    need(len(seq)==3 and seq[0].type=="identifier" and seq[1].type=="="
         and _NAME.fullmatch(seq[0].text),"expected one plain local declaration")
    return seq[0].text,seq[2]


class Reader:
    def __init__(self,lang):
        self.python = lang=="python"
        self.left = 2048
        self.memo = {}

    def spend(self,n=1):
        self.left -= n
        limit(self.left>=0)

    def local(self,name,stmt,depth):
        # Validate the live range back to the binding. Intervening initializers
        # must themselves consist only of plain values and earlier locals.
        need(_NAME.fullmatch(name),"expected a plain local")
        prev = stmt.prev_named_sibling
        while prev:
            self.spend()
            if not prev.is_extra:
                key,expr = _definition(prev,self.python)
                if prev.id not in self.memo:
                    self.memo[prev.id] = self.value(expr,prev,depth+1)
                if name==key:
                    return self.memo[prev.id]
            prev = prev.prev_named_sibling
        need(False,"unresolved input value")

    def value(self,node,stmt,depth=0):
        self.spend()
        limit(depth<=DEPTH and node.end_byte-node.start_byte<=65536)
        kind = node.type
        if kind in ("identifier","shorthand_property_identifier"):
            return self.local(node.text,stmt,depth)
        if kind=="parenthesized_expression":
            seq = parts(node)
            need(len(seq)==3)
            return self.value(seq[1],stmt,depth+1)
        if kind in ("true","false"):
            return kind=="true"
        if kind in ("none","null"):
            return None
        if kind=="string":
            return _string(node)
        if kind in ("number","integer","float","unary_operator","unary_expression"):
            return _number(node.text)
        if kind in ("array","list"):
            items = []
            for child in _entries(node):
                if child.type in ("spread_element","list_splat"):
                    seq = parts(child)
                    need(len(seq)==2)
                    v = self.value(seq[1],stmt,depth+1)
                    need(type(v) is list,"expected an ordinary array")
                    self.spend(len(v))
                    items.extend(v)
                else:
                    items.append(self.value(child,stmt,depth+1))
                limit(len(items)<=WIDTH)
            return items
        if kind in ("object","dictionary"):
            obj = {}
            for child in _entries(node):
                seq = parts(child)
                if child.type in ("spread_element","dictionary_splat"):
                    need(len(seq)==2)
                    v = self.value(seq[1],stmt,depth+1)
                    need(type(v) is dict,"expected an ordinary object")
                    self.spend(len(v))
                    obj.update(v)
                elif child.type=="shorthand_property_identifier":
                    obj[child.text.decode()] = self.value(child,stmt,depth+1)
                else:
                    need(child.type=="pair" and len(seq)==3 and seq[1].type==":","expected a direct field")
                    key = _key(seq[0])
                    need(self.python or key!="__proto__","special prototype property")
                    obj[key] = self.value(seq[2],stmt,depth+1)
                limit(len(obj)<=WIDTH)
            return obj
        need(False,"expected a closed literal or local value")


def read(node,lang,index):
    need(lang in LANGUAGES,"unsupported value language")
    limit(node is not None and node.end_byte-node.start_byte<=65536)
    need(node and not node.has_error and node.parent and node.parent.type in ("expression_statement","return_statement")
         and node.child_by_field_name("function") and node.child_by_field_name("function").type=="identifier",
         "expected a plain statement call")
    stmt = node.parent
    need(stmt.parent and stmt.parent.type in ("program","module","statement_block","block"))
    try:
        args = arguments(node,lang)
    except Unresolved:
        need(False,"expected fixed positional inputs")
    need(index<len(args)<=8,"missing or excessive arguments")
    parser = Reader(lang)
    values = [parser.value(a,stmt) for a in args]
    return args[index],values[index]


def project(value,fields,domain=None):
    remaining = NODES

    def visit(v,depth):
        nonlocal remaining
        remaining -= 1
        limit(depth<=DEPTH and remaining>=0)
        if type(v) is dict:
            entries,extra = [],0
            for k,t in v.items():
                name = domain.name(k) if domain else fields.get(k)
                if name is None:
                    name = "u"+str(extra)
                    extra += 1
                entries.append([name,len(k),visit(t,depth+1)])
            return ["object",entries]
        if type(v) is list:
            return ["array",[visit(t,depth+1) for t in v]]
        if domain and v is not None:
            return domain.atom(v)
        if type(v) is str:
            return ["string",len(v)]
        if v is None:
            return ["null"]
        need(type(v) in (int,bool,float))
        return [{bool:"boolean",int:"integer",float:"number"}[type(v)]]

    return visit(value,0)
