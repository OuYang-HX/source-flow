"""Lower a single-parameter, ordinary drawing procedure without evaluating source."""
import re

from . import handle_guards, handle_syntax
from .model import children
from .name_checks import _ECMA, _name
from .predicates import parts
from .range_program import HIGH, limit, need
from .storage_branches import _bare_return
from .structure import position

_LITERALS = {"java":"decimal_integer_literal","python":"integer","go":"int_literal",
             "rust":"integer_literal","c":"number_literal","cpp":"number_literal"}
_CONNECT = {b"&&":"and",b"and":"and",b"||":"or",b"or":"or"}
_COMPARE = {b"<":"<",b"<=":"<=",b">":">",b">=":">=",b"==":"==",b"!=":"!=",b"===":"==",b"!==":"!="}


def _one(node):
    items = children(node)
    need(len(items)==1)
    return items[0]


def _contains(outer,inner):
    return outer.start_byte<=inner.start_byte and inner.end_byte<=outer.end_byte


class Lower:
    def __init__(self,fn,lang,node):
        self.lang,self.node = lang,node
        self.target = node.parent
        need(self.target and self.target.type=="expression_statement" and children(self.target)==[node],
             "select one complete direct call")
        params,self.rows,_ = handle_syntax.procedure(fn,lang,False)
        need(len(params)==1,"expected one ordinary integer parameter")
        if lang in ("c","cpp"):
            root = fn.parent
            limit(root.end_byte<=262144 and root.descendant_count<=8192)
            need(not root.has_error and not any(t in root.text for t in (b"#",b"??",b"%:",b"\\")),
                 "uncertain preprocessing")
        if lang in _ECMA:
            pending = [fn.child_by_field_name("body")]
            while pending:
                part = pending.pop()
                need(part.type not in ("function_declaration","with_statement","variable_declaration"),
                     "unconfirmed variable binding")
                pending.extend(children(part))
        self.parameter = position(params[0])
        name = _name(params[0])
        self.ids = {name:0}
        self.fixed = {name} if lang=="rust" else set()
        self.remaining = 512
        self.calls = 0
        self.statements = 0

    def charge(self,depth):
        self.remaining -= 1
        limit(self.remaining>=0 and depth<=40)

    def term(self,node,depth=0):
        self.charge(depth)
        kind = node.type
        if kind=="identifier":
            key = _name(node)
            need(key in self.ids,"unresolved integer name")
            return ["read",self.ids[key]]
        if kind==_LITERALS.get(self.lang,"number"):
            need(re.fullmatch(rb"0|[1-9][0-9]{0,9}",node.text) and int(node.text)<=HIGH,
                 "expected a signed decimal int32 operand")
            return ["int",int(node.text)]
        if kind=="parenthesized_expression":
            return self.term(_one(node),depth+1)
        tokens = parts(node)
        if kind in ("unary_expression","unary_operator") and len(tokens)==2 and tokens[0].text==b"-":
            return ["neg",self.term(tokens[1],depth+1)]
        need(kind in ("binary_operator","binary_expression") and len(tokens)==3
             and tokens[1].text in (b"+",b"-",b"*"),"unsupported integer expression")
        return [tokens[1].text.decode(),self.term(tokens[0],depth+1),self.term(tokens[2],depth+1)]

    def test(self,node,depth=0):
        self.charge(depth)
        if node.type=="parenthesized_expression":
            return self.test(_one(node),depth+1)
        items = parts(node)
        if node.type in ("unary_expression","not_operator") and len(items)==2 and items[0].text in (b"!",b"not"):
            return ["not",self.test(items[1],depth+1)]
        need(node.type in ("binary_expression","comparison_operator","boolean_operator") and len(items)==3,
             "expected an integer comparison")
        op = items[1].text
        if op in _CONNECT:
            return [_CONNECT[op],self.test(items[0],depth+1),self.test(items[2],depth+1)]
        need(op in _COMPARE,"unsupported integer predicate")
        return [_COMPARE[op],self.term(items[0],depth+1),self.term(items[2],depth+1)]

    def store(self,row,depth):
        target,value,mode = handle_syntax.statement(row,self.lang)
        need(target and mode!="call","unresolved effect in the observed prefix")
        name = _name(target)
        expr = self.term(value)
        existing = name in self.ids
        if self.lang=="python":
            if not existing:
                self.ids[name] = len(self.ids)
        elif mode=="assign":
            need(existing and name not in self.fixed,"assignment to an unconfirmed local")
        else:
            need(not existing and not depth,"ambiguous or branch-local declaration")
            self.ids[name] = len(self.ids)
            if mode=="fixed":
                self.fixed.add(name)
        limit(len(self.ids)<=32)
        return dict(op="set",slot=self.ids[name],value=expr,at=position(row))

    def block(self,rows,depth=0):
        limit(depth<=12)
        code = []
        for row in rows:
            self.statements += 1
            limit(self.statements<=128)
            if row==self.target:
                name,args = handle_syntax.call(self.node,self.lang)
                need(name not in self.ids and 1<=len(args)<=16,"expected a direct call with scalar arguments")
                self.calls += 1
                code.append(dict(op="observe",at=position(self.node),arguments=[self.term(a) for a in args],
                                 locations=[position(a) for a in args]))
                break
            if _bare_return(row,self.lang):
                code.append(dict(op="exit",at=position(row)))
                break
            decision = handle_guards.split(row,self.lang,(),classify=self.test,bare_return=True)
            if decision is None:
                code.append(self.store(row,depth))
                continue
            test,_,yes,no = decision
            inside = _contains(row,self.target)

            def arm(seq):
                if inside and not any(_contains(child,self.target) for child in seq):
                    return []
                return self.block(seq,depth+1)

            code.append({"op":"if","at":position(row),"test":test,"then":arm(yes),"else":arm(no)})
            if inside:
                break
        return code

    def program(self):
        body = self.block(self.rows)
        need(self.calls==1,"selected call is outside the ordinary prefix")
        return body
