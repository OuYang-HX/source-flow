"""Symbolic value numbering for live scalar copies on individual acyclic paths."""
import re

from .argument_sources import _CALL, _LANGUAGES
from .control_prefix import prefix
from .decision_errors import Exhausted
from .predicates import declared, parts
from .range_program import need
from .result_events import group
from .structure import FUNCTIONS, position

_OPS = ("+","-","*")
_INT = {"integer","integer_literal","number_literal","number","decimal_integer_literal","int_literal"}
_CMP = ("==","!=","===","!==","<",">","<=",">=")


def limit(ok):
    if not ok:
        raise Exhausted("integer expression graph budget exceeded")


class Syntax:
    """Represent a constant by its equality class within this query, never its text."""
    def __init__(self,unit,links=None,frame=None):
        need(unit.lang in _LANGUAGES and unit.node.type in FUNCTIONS and not unit.node.has_error,
             "expected an ordinary procedure")
        limit(unit.node.descendant_count<=4096 and unit.node.end_byte-unit.node.start_byte<=262144)
        self.ir = ir = unit.ir
        limit(not ir.exhausted and len(ir.slots)<=64 and len(ir.blocks)<=256)
        need(not ir.reasons and ir.graph is unit.cfg,"incomplete integer bindings or control flow")
        self.links,self.frame = links,frame
        self.constants = {} if links is None else links.constants
        self.remaining = 1024

    def value(self,node,depth=0):
        self.remaining -= 1
        limit(depth<=32 and self.remaining>=0)
        node = group(node)
        if node.type in _CALL and self.links is not None:
            return self.links.capture(self,node,depth)
        if node.type=="identifier":
            slot = self.ir.bindings.declaration(node)
            need(slot in self.ir.slots,"unknown integer operand")
            return ["slot",self.ir.slots[slot]]
        if node.type in _INT:
            need(node.end_byte-node.start_byte<=16 and re.fullmatch(rb"0|[1-9][0-9]*",node.text),
                 "expected a plain decimal integer")
            return ["constant",self.constants.setdefault(node.text,len(self.constants))]
        seq = parts(node)
        if node.type in ("unary_expression","unary_operator") and len(seq)==2 and seq[0].type=="-":
            return ["negative",self.value(seq[1],depth+1)]
        need(node.type in ("binary_expression","binary_operator") and len(seq)==3 and seq[1].type in _OPS,
             "expected a pure integer expression")
        return [seq[1].type,self.value(seq[0],depth+1),self.value(seq[2],depth+1)]

    def test(self,node):
        expr = group(node)
        parts_ = parts(expr)
        need(expr.type in ("binary_expression","comparison_operator") and len(parts_)==3 and parts_[1].type in _CMP,
             "expected a simple branch comparison")
        return [self.value(parts_[0]),self.value(parts_[2])]

    def bindings(self):
        result = []
        seen = set()
        for name,key,scope,visible in self.ir.bindings.locals_in_order():
            need(key not in seen and name in self.ir.slots and self.ir.slots[name]==len(result),
                 "shadowed or unresolved integer slot")
            seen.add(key)
            storage = declared(name,self.ir.lang)
            need(storage in ("integer","dynamic","infer"),"expected plain integer storage")
            if storage=="dynamic":
                hint = name.parent.child_by_field_name("type")
                need(not hint or hint.text.lstrip(b": ").strip() in (b"int",b"number"),"non-numeric binding")
            result.append(dict(site=position(name),scope=position(scope),visible=visible,
                               parameter=name in self.ir.params))
        return result

    def capture(self,unit,node):
        need(node.type in ("binary_expression","binary_operator") or self.links is not None and node.type in _CALL,
             "expected a binary arithmetic expression or linked helper")
        root,order = prefix(unit,node)
        ir = self.ir
        # Validate the enclosing expression too. A sibling cannot silently
        # invalidate the chosen value before the observed operand is reached.
        host = self.value(root)
        selected = self.value(node)
        indices = {b:i for i,b in enumerate(order)}
        rows = []
        for b in order[:-1]:
            code,kind = ir.code[b],ir.blocks[b]["kind"]
            edges = {label:indices.get(dst) for dst,label in ir.succ[b]}
            if kind=="branch":
                need(edges.keys()=={"true","false"} and len(code)==1 and code[0].action.kind=="test")
                rows.append(dict(kind="branch",at=position(ir.nodes[b]),operands=self.test(code[0].action.value),
                                 next=[edges["true"],edges["false"]]))
                continue
            need(kind in ("entry","statement") and edges.keys()=={"next"} and edges["next"] is not None,
                 "unsupported expression prefix")
            writes = []
            for ins in code:
                a = ins.action
                need(a.kind=="bind" and not ins.conditional and ins.slot in ir.slots and a.value is not None,
                     "expected a pure direct integer write")
                writes.append(dict(slot=ir.slots[ins.slot],at=position(a.target),value=self.value(a.value)))
            rows.append(dict(kind="writes",items=writes,next=[edges["next"]]))
        extra = dict(host=host,calls=self.links.calls) if self.links is not None else {}
        return dict(program=rows,slots=self.bindings(),selected=selected,**extra)


class Numbers:
    def __init__(self):
        self.terms = {}
        self.remaining = 32768

    def number(self,term):
        key = self.terms.setdefault(term,len(self.terms))
        limit(key<2048)
        return key

    def evaluate(self,form,env,depth=0):
        self.remaining -= 1
        limit(self.remaining>=0 and depth<=32)
        need(type(form) is list and len(form) in (2,3))
        op = form[0]
        if len(form)==3:
            need(op in _OPS)
            a,b = (self.evaluate(t,env,depth+1) for t in form[1:])
            if op in ("+","*") and a>b:
                a,b = b,a
            return self.number((op,a,b))
        if op=="negative":
            return self.number((op,self.evaluate(form[1],env,depth+1)))
        k = form[1]
        need(type(k) is int and 0<=k<1024)
        if op=="slot":
            need(k<len(env) and env[k] is not None,"uninitialized integer read")
            return env[k][0]
        need(op=="constant")
        return self.number((op,k))
