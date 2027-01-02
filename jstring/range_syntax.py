"""Lower a single-parameter, ordinary drawing procedure without evaluating source."""
import re

from . import handle_guards, handle_syntax
from .argument_sources import _CALL
from .direct_calls import parameters
from .event_order import _Unknown
from .model import children
from .ticket_returns import _return_expression, _signature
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


class Expansion:
    """Share budgets, never share a symbol table or parameter slots."""
    def __init__(self,table,finite=False,*,links=None,reverse=None):
        self.reverse = reverse
        self.linked = links is not None or reverse is not None
        self.links = links
        self.table = table
        self.finite = finite
        self.calls = self.steps = 0

    def charge(self):
        self.steps += 1
        limit(self.steps<=128)


class Lower:
    def __init__(self,fn,lang,node,*,expansion=None,stack=(),inner=False,focus=None,context=None,observer=None,callee=None,receiver=None):
        self.callee = callee
        self.receiver = receiver
        self.observed = {}
        self.lang,self.node = lang,node
        self.shared = expansion or Expansion(None)
        self.stack = (*stack,fn)
        self.focus,self.context = focus,context
        self.observer = observer
        self.target = node.parent if node is not None and focus is None else node
        if context=="condition" and lang in ("rust","c","cpp") and node.parent.type=="expression_statement":
            self.target = node.parent
        self.buffer = None
        self.operands = {}
        self.host = None
        if self.target is not None and focus is None:
            if self.target.type!="expression_statement" or children(self.target)!=[node]:
                from .range_locations import _statement
                need(context is None and observer is None,"expected one complete call statement")
                self.target,self.host = _statement(node,lang)
        limit(fn.descendant_count<=2048)
        params = parameters(fn,lang)
        root = callee is not None and not inner
        need(len(params)<=1 if root else 1<=len(params)<=8 if inner or self.target is None else len(params)==1,
             "unexpected integer procedure arity")
        returns_value = context in ("return","tail") or self.host in ("return","tail")
        try:
            body = _signature(fn,lang,params,procedure=self.target is not None and not returns_value,
                              exported=self.shared.linked)
        except _Unknown:
            if context not in ("local","condition","dispatch") and self.host!="local":
                raise
            body = _signature(fn,lang,params,exported=self.shared.linked)
        self.value_exits = self.target is None or self.focus is not None or self.host is not None
        self.rows = children(body)
        if lang=="go" and len(self.rows)==1 and self.rows[0].type=="statement_list":
            self.rows = children(self.rows[0])
        limit(len(self.rows)<=48)
        if lang in ("c","cpp"):
            root = fn.parent
            limit(root.end_byte<=262144 and root.descendant_count<=8192)
            # A snapshot book has already validated the complete unit and
            # admits only explicit declaration headers before this function.
            region = fn if self.shared.linked else root
            need(not root.has_error and not any(t in region.text for t in (b"#",b"??",b"%:",b"\\")),
                 "uncertain preprocessing")
        if lang in _ECMA:
            pending = [fn.child_by_field_name("body")]
            while pending:
                part = pending.pop()
                need(part.type not in ("function_declaration","with_statement","variable_declaration"),
                     "unconfirmed variable binding")
                pending.extend(children(part))
        self.formals = [position(param) for param in params]
        self.parameter = self.formals[0] if params else None
        self.ids = {_name(param):i for i,param in enumerate(params)}
        self.arity = len(params)
        need(len(self.ids)==self.arity,"ambiguous parameter binding")
        self.fixed = set(self.ids) if lang=="rust" else set()
        self.remaining = 512
        self.calls = self.switch_depth = 0

    def invoke(self,node,depth):
        links = self.shared.links
        edge = {}
        if links is not None:
            from .range_links import path
            fn,name,args = links.resolve(self.stack[-1],node,self.ids)
            edge = dict(sourceFile=path(links.file_of(self.stack[-1])),targetFile=path(links.file_of(fn)))
        else:
            need(self.shared.table is not None,"local integer helpers are disabled")
            name,args = handle_syntax.call(node,self.lang)
            fn = self.shared.table.get(name.decode())
            need(fn is not None and name not in self.ids,"missing or shadowed helper")
        need(fn not in self.stack,"recursive integer helper")
        self.shared.calls += 1
        self.shared.charge()
        limit(len(self.stack)<=6 and self.shared.calls<=24)
        if links is None and (self.lang=="python" or self.lang in _ECMA):
            # A later local declaration can bind earlier uses, too.
            pending = [self.stack[-1].child_by_field_name("body")]
            while pending:
                item = pending.pop()
                if item.type=="identifier" and item.text==name:
                    need(item.parent.type in _CALL and item==item.parent.child_by_field_name("function"),
                         "ambiguous local helper name")
                pending.extend(children(item))
        child = Lower(fn,self.lang,None,expansion=self.shared,stack=self.stack)
        need(len(args)==child.arity,"helper arity mismatch")
        arguments = [self.term(a,depth+1) for a in args]
        slot = len(self.ids)
        limit(slot<32)
        self.ids[slot] = slot
        self.buffer.append(dict(op="invoke",at=position(node),target=position(fn),slot=slot,
                                arguments=arguments,body=child.block(child.rows),**edge))
        return ["read",slot]

    def charge(self,depth):
        self.remaining -= 1
        limit(self.remaining>=0 and depth<=40)

    def term(self,node,depth=0):
        self.charge(depth)
        kind = node.type
        if kind in _CALL:
            return self.invoke(node,depth)
        if kind=="identifier":
            key = _name(node)
            need(key in self.ids,"unresolved integer name")
            return ["read",self.ids[key]]
        if kind==_LITERALS.get(self.lang,"number"):
            # C-family grammars can include the minus in number_literal.
            need(re.fullmatch(rb"-?(?:0|[1-9][0-9]{0,9})",node.text) and abs(int(node.text))<=HIGH,
                 "expected a signed decimal int32 operand")
            return ["int",int(node.text)]
        if kind=="parenthesized_expression":
            return self.term(_one(node),depth+1)
        tokens = parts(node)
        if kind in ("unary_expression","unary_operator") and len(tokens)==2 and tokens[0].text==b"-":
            return ["neg",self.term(tokens[1],depth+1)]
        need(kind in ("binary_operator","binary_expression") and len(tokens)==3
             and (tokens[1].text in (b"+",b"-",b"*") or self.shared.finite and
                  tokens[1].text in (b"/",b"//",b"%")),"unsupported integer expression")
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
        # Calls in the right side of a short-circuit test execute only there.
        outer,self.buffer = self.buffer,[]
        comparison = [_COMPARE[op],self.term(items[0],depth+1),self.term(items[2],depth+1)]
        prelude,self.buffer = self.buffer,outer
        return ["with",prelude,comparison] if prelude else comparison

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

    def operand(self,node):
        expr = self.operands.get(node,node)
        if type(expr) is tuple:
            return ["divisor",self.term(expr[0]),self.term(expr[1])]
        return self.term(expr)

    def block(self,rows,depth=0,nesting=0):
        limit(depth<=12)
        code = []
        for row in rows:
            self.buffer = code
            self.shared.charge()
            if row==self.target:
                if self.context=="condition":
                    self.calls += 1
                    test = self.test(handle_guards._unwrap(self.focus))
                    code.append(dict(op="observe",context="condition",at=position(self.node),
                                     arguments=[["truth",test]],locations=[position(self.focus)]))
                    break
                extra = {}
                if self.host:
                    extra["host"] = dict(kind=self.host,at=position(row))
                    if self.host=="local":
                        binding,_,mode = handle_syntax.statement(row,self.lang)
                        key = _name(binding)
                        if mode=="assign":
                            need(key in self.ids and key not in self.fixed,"unconfirmed local destination")
                        elif self.lang!="python":
                            need(key not in self.ids,"ambiguous initializer")
                        if self.receiver is None:
                            callee = self.node.child_by_field_name("function") or self.node.child_by_field_name("name")
                            need(callee and callee.text!=key,"call hidden by the destination binding")
                if self.focus is None:
                    if self.receiver:
                        from .range_targets import qualified
                        need(self.callee is None and not self.context and self.observer is None)
                        name,args,receiver = qualified(self.node,self.lang,self.stack[-1])
                        need(name not in self.ids,"ambiguous external receiver")
                        self.observed["receiverSite"] = receiver
                        extra["receiverKey"] = receiver["identity"]
                    elif self.callee is None:
                        name,args = handle_syntax.call(self.node,self.lang)
                        need(name not in self.ids,"ambiguous integer call")
                    else:
                        target,_,args = self.shared.reverse.resolve(self.stack[-1],self.node,self.ids)
                        need(target==self.callee,"inconsistent incoming binding")
                    arrival = self.context=="arrival"
                    need((0 if arrival else 1)<=len(args)<=16,
                         "expected a direct call with scalar arguments")
                    if arrival:
                        extra = dict(context="arrival")
                else:
                    args = [self.focus]
                    extra = dict(context=self.context)
                    if self.context=="local":
                        target,_,mode = handle_syntax.statement(row,self.lang)
                        key = _name(target)
                        if mode=="assign":
                            need(key in self.ids and key not in self.fixed,"unconfirmed local destination")
                        elif self.lang!="python":
                            need(key not in self.ids,"ambiguous initializer")
                self.calls += 1
                if self.observer is not None:
                    need(nesting and self.focus is None and name==self.observer.encode(),
                         "expected the declared observer in a bounded loop")
                    extra["observer"] = self.observer
                action = "visit" if self.observer is not None else "observe"
                code.append(dict(op=action,at=position(self.node),arguments=[self.operand(a) for a in args],
                                 locations=[position(a) for a in args],**extra))
                if action=="visit":
                    continue
                break
            helper = self.target is None
            if row.type in ("switch_statement","switch_expression","expression_switch_statement"):
                from .switch_program import lower_step
                inside = bool(self.target is not None and _contains(row,self.target))
                code.append(lower_step(self,row,depth,nesting,inside))
                if inside and self.observer is None:
                    break
                continue
            if self.shared.finite or self.switch_depth:
                from . import range_loops
                if (nesting or self.switch_depth) and (transfer:=range_loops.control(row)):
                    code.append(transfer)
                    break
                if self.shared.finite and (loop:=range_loops.lower_loop(self,row,depth,nesting)):
                    code.append(loop)
                    if self.observer is not None and not nesting and _contains(row,self.target):
                        break
                    continue
                if change:=range_loops.update(self,row):
                    code.append(change)
                    continue
            if _bare_return(row,self.lang):
                need(not helper,"value helper returned no value")
                code.append(dict(op="exit",at=position(row)))
                if self.context=="arrival" and row.end_byte<=self.target.start_byte:
                    continue
                break
            if self.value_exits and (row.type=="return_statement" or self.lang=="rust" and
                    (row.type=="return_expression" or row.type=="expression_statement" and
                     _one(row).type=="return_expression" or not depth and row==rows[-1] and
                     row.type not in ("expression_statement","let_declaration"))):
                value = self.term(_return_expression(row,self.lang))
                code.append(dict(op="return" if helper else "exit",at=position(row),value=value))
                break
            decision = handle_guards.split(row,self.lang,(),classify=self.test,bare_return=True,
                                           value_return=self.value_exits,
                                           loop_control=bool(nesting or self.switch_depth))
            if decision is None:
                code.append(self.store(row,depth))
                continue
            test,_,yes,no = decision
            # Inside an observed loop both arms and the suffix can affect later visits.
            inside = not helper and _contains(row,self.target) and not (self.observer and nesting)

            def arm(seq):
                if inside and not any(_contains(child,self.target) for child in seq):
                    return []
                return self.block(seq,depth+1,nesting)

            code.append({"op":"if","at":position(row),"test":test,"then":arm(yes),"else":arm(no)})
            if inside:
                break
        return code

    def program(self):
        body = self.block(self.rows)
        need(self.calls==1,"selected call is outside the ordinary prefix")
        return body
