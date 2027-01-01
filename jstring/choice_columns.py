"""Bounded per-row integer projections, without catalogs or query execution."""
from itertools import product
import operator
import re

from .sql_columns import _Query, _key, _ref
from .sql_projection import _budget, _kinds, _need, _parts, _tokens

_ARITH = {"+":operator.add,"-":operator.sub,"*":operator.mul}
_COMPARE = {"=":operator.eq,"<>":operator.ne,"!=":operator.ne,"<":operator.lt,
            "<=":operator.le,">":operator.gt,">=":operator.ge}
_BOOL = {"keyword_and":operator.and_,"keyword_or":operator.or_}
_RANK = {"keyword_or":1,"keyword_and":2,"keyword_not":3,**dict.fromkeys(_COMPARE,4),"+":5,"-":5,"*":6}
_LIMIT = "SQL choice expression limit exceeded"


def _precedence(node,op,right=False):
    # Reject grammar extensions with a different PostgreSQL grouping.
    if node.type!="binary_expression":
        return
    parts = _parts(node)
    _need(len(parts)==3 and parts[1].type in _RANK)
    inner = parts[1].type
    _need(_RANK[inner]>_RANK[op] or _RANK[inner]==_RANK[op] and (
        not right and op not in _COMPARE or inner==op and op in _BOOL),"ambiguous SQL precedence")


class Columns(_Query):
    def __init__(self,ev,file,node,lang,contract):
        super().__init__(file,contract["entry"])
        _need(lang=="sql" and node.type=="statement" and node.parent.type=="program" and not node.has_error,
              "select a complete outer SQL statement")
        _budget(node.descendant_count<=4096 and node.end_byte-node.start_byte<=262144,_LIMIT)
        _tokens(node,ev._data[file],scoped=True)
        self.statement,self.where,self.calls = node,None,[]
        self.compiled = {}
        outputs = self.heading(node)
        self.arguments = [expr for expr,_,_ in outputs]
        self.params = self.slots
        _need(len(self.slots)==len(contract["domains"]),"unexpected source width")
        grid = list(product(*contract["domains"]))
        self.inputs = list(zip(*grid))
        self.size = len(grid)
        self.left = 32768
        live = self.column(*self.where) if self.where else (True,)*self.size
        _need(type(live[0]) is bool,"expected a Boolean SQL filter")
        cols = [self.column(expr,scope) for expr,scope,_ in outputs]
        _need(all(type(c[0]) is int for c in cols),"expected integer output columns")
        self.results = {row:tuple(col[i] for col in cols) if live[i] else None for i,row in enumerate(grid)}

    def layout(self,parts,*,export=False,names=(),boundary=None):
        _need(boundary is None,"declare inputs on one relation alias")
        return super().layout(parts,export=export,names=names)

    def source(self,node):
        if node is None:
            return super().source(node)
        parts = _parts(node)
        if _kinds(parts)!=("keyword_from","relation","where"):
            return super().source(node)
        _need(node.parent==self.statement,"expected an outer row filter")
        pred = _parts(parts[2])
        _need(len(pred)==2 and pred[0].type=="keyword_where")
        scope = self.relation(parts[1])
        self.where = pred[1],scope
        return scope

    def column(self,node,scope,depth=0):
        _budget(depth<=48,_LIMIT)
        if node not in self.compiled:
            self.left -= self.size
            _budget(self.left>=0 and len(self.compiled)<512,_LIMIT)
            self.compiled[node] = self.compute(node,scope,depth)
        return self.compiled[node]

    def compute(self,node,scope,depth):
        def child(n):
            return self.column(n,scope,depth+1)

        if scope is None:
            return self.inputs[self.slots.index(node)]
        parts = _parts(node)
        if node.type=="field":
            owner,cols = scope
            _need(len(parts)==1 or len(parts)==3 and parts[1].type=="." and _ref(parts[0])==owner,
                  "ambiguous SQL column owner")
            key = _key(parts[-1])
            _need(key in cols,"unbound SQL column")
            expr,frame,_ = cols[key]
            return self.column(expr,frame,depth+1)
        if node.type=="literal":
            _need(node.end_byte-node.start_byte<=6 and re.fullmatch(rb"-?(0|[1-9][0-9]{0,4})",node.text)
                  and abs(int(node.text))<=32767,"expected small nonnull SQL integers")
            return (int(node.text),)*self.size
        if node.type=="parenthesized_expression" and len(parts)==3 and _kinds(parts)[::2]==("(",")"):
            return child(parts[1])
        if node.type=="case":
            _need(len(parts)>=8 and (len(parts)-4)%4==0 and parts[0].type=="keyword_case"
                  and parts[-3].type=="keyword_else" and parts[-1].type=="keyword_end",
                  "expected a searched CASE with an ELSE arm")
            result = child(parts[-2])
            for i in reversed(range(1,len(parts)-3,4)):
                _need(parts[i].type=="keyword_when" and parts[i+2].type=="keyword_then")
                cond,arm = child(parts[i+1]),child(parts[i+3])
                _need(type(cond[0]) is bool and type(arm[0]) is type(result[0]))
                result = tuple(a if ok else b for ok,a,b in zip(cond,arm,result,strict=True))
            return result
        if node.type=="unary_expression" and len(parts)==2 and parts[0].type=="keyword_not":
            _precedence(parts[1],"keyword_not")
            values = child(parts[1])
            _need(type(values[0]) is bool)
            return tuple(not x for x in values)
        _need(node.type=="binary_expression" and len(parts)==3,"unsupported SQL column operation")
        op = parts[1].type
        _need(op in _RANK and op!="keyword_not")
        _precedence(parts[0],op)
        _precedence(parts[2],op,True)
        lhs,rhs = child(parts[0]),child(parts[2])
        expected = bool if op in _BOOL else int
        _need(type(lhs[0]) is expected and type(rhs[0]) is expected,"ambiguous SQL conversion")
        apply = (_BOOL if op in _BOOL else _COMPARE if op in _COMPARE else _ARITH)[op]
        result = tuple(map(apply,lhs,rhs))
        if op in _ARITH:
            _need(all(-32767<=v<=32767 for v in result),"SQL integer outside the exact domain")
        return result

    def observe(self,values):
        return self.results[values]
