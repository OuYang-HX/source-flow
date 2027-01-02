"""Lower only the continuation of an observed status call to result operations."""
import re

from .ir import contains
from .predicates import declared, parts
from .range_program import need
from .result_paths import MAX_EVENTS, limit
from .structure import position


_INT = {"integer","number","decimal_integer_literal","number_literal","int_literal","integer_literal"}
_OP = {"<","<=",">",">=","==","!=","===","!=="}


def group(node):
    while node is not None and node.type in ("condition_clause","parenthesized_expression","expression_list"):
        items = [c for c in parts(node) if c.is_named]
        need(len(items)==1 and not any(c.type in (",",";") for c in parts(node)),"complex status expression")
        node = items[0]
    return node


def integer(node):
    if node.type in ("unary_operator","unary_expression"):
        items = parts(node)
        if len(items)==2 and items[0].type in ("+","-"):
            node = group(items[1])
    return (node.type in _INT and node.end_byte-node.start_byte<=16
            and re.fullmatch(rb"(?:0|[1-9][0-9]*)",node.text))


def comparison(test):
    items = parts(test)
    need(test.type in ("comparison_operator","binary_expression") and len(items)==3 and items[1].type in _OP,
         "expected an explicit integer comparison in an if condition")
    left,right = group(items[0]),group(items[2])
    if integer(left):
        return right
    need(integer(right),"expected a comparison with one integer literal")
    return left


class Program:
    def __init__(self,ir,call):
        self.ir = ir
        self.call = call
        self.events,self.locations,self.indices = [],[],{}
        matches = [(b,i) for b,code in enumerate(ir.code) for i,ins in enumerate(code)
                   if ins.action.value is not None and contains(ins.action.value,call)]
        need(len(matches)==1 and ir.blocks[matches[0][0]]["reachable"],"expected one reachable status call")
        self._index(matches[0])

    def _index(self,loc):
        if loc not in self.indices:
            limit(len(self.locations)<MAX_EVENTS)
            self.indices[loc] = len(self.locations)
            self.locations.append(loc)
            self.events.append(None)
        return self.indices[loc]

    def _local(self,slot):
        need(slot in self.ir.slots and declared(slot,self.ir.lang) in ("infer","integer","dynamic"),
             "expected a plain integer binding")
        return self.ir.slots[slot]

    def _read(self,value):
        need(value is not None and value.type=="identifier","expected a direct local integer read")
        return self._local(self.ir.bindings.declaration(value))

    def _tail(self,node):
        if self.ir.lang!="rust":
            return False
        body = self.ir.node.child_by_field_name("body")
        return node.parent==body and parts(body)[-2]==node and node.type!="expression_statement"

    def _lower(self,b,i,start):
        ir = self.ir
        block = ir.blocks[b]["kind"]
        node = ir.nodes[b]
        if b==1:
            while node.child_count:
                node = node.child(node.child_count-1)
            return dict(kind="exit",at=position(node))
        need(block in ("branch","statement","return"),"unsupported result continuation")
        if not ir.code[b]:
            return dict(kind="pass",at=position(node))
        ins = ir.code[b][i]
        action = ins.action
        value = group(action.value)
        at = position(ins.region)
        if start:
            if action.kind=="test" and block=="branch":
                need(comparison(value)==self.call,"expected a direct result comparison")
                return dict(kind="inline",at=at)
            need(value==self.call,"result passed onward or used in a larger expression")
            if action.kind=="return":
                return dict(kind="forward",at=at)
            if action.kind=="expr":
                if self._tail(node):
                    return dict(kind="forward",at=at)
                need(ir.lang!="rust" or node.type=="expression_statement" and node.child(node.child_count-1).type==";",
                     "possible implicit Rust return")
                return dict(kind="discard",at=position(value))
            need(action.kind=="bind","result forwarded to the caller")
            return dict(kind="start",slot=self._local(ins.slot),at=at)
        if action.kind=="test" and block=="branch":
            if value.type in ("identifier","true","false","boolean_literal"):
                # A bare truth test may itself be a status check under another policy.
                need(value.type!="identifier" or ir.bindings.declaration(value) in ir.slots,
                     "unbound branch input")
                return dict(kind="branch",at=at)
            return dict(kind="compare",fromSlot=self._read(comparison(value)),at=at)
        if action.kind=="bind":
            event = dict(kind="write",slot=self._local(ins.slot),at=at)
            if value is not None and not integer(value):
                event["fromSlot"] = self._read(value)
            return event
        if action.kind=="return":
            event = dict(kind="return",at=at)
            if value is not None and not integer(value):
                event["fromSlot"] = self._read(value)
            return event
        if action.kind=="expr" and value is not None and value.type=="identifier":
            if self._tail(node):
                return dict(kind="return",at=at,fromSlot=self._read(value))
            self._read(value)
            need(ir.lang!="rust" or node.type=="expression_statement","possible implicit Rust return")
            return dict(kind="pass",at=at)
        need(False,"possible effect or unsupported transfer before result check")

    def read(self,pc):
        if self.events[pc] is None:
            self.events[pc] = self._lower(*self.locations[pc],pc==0)
        return self.events[pc]

    def follow(self,pc):
        event = self.events[pc]
        if "next" not in event:
            block,i = self.locations[pc]
            if i+1<len(self.ir.code[block]):
                targets = [(block,i+1)]
            else:
                edges = self.ir.succ[block]
                need(all(kind in ("true","false","next") for _,kind in edges),"exceptional result control flow")
                targets = [(dst,0) for dst,_ in edges]
            event["next"] = [self._index(t) for t in targets]
        return event["next"]
