"""Bounded explicit real/double-precision projection slices in PostgreSQL syntax."""
from . import binary_value as bv
from .binary_source import Arithmetic
from .query_outline import _statement
from .sql_columns import _Query, _key, _ref
from .sql_projection import _budget, _kinds, _need, _parts, _tokens

_LIMIT = "floating projection work limit exceeded"
_SHAPE = "expected explicitly cast floating-point columns"
_RANK = {"+":1,"-":1,"*":2,"/":2}


class Columns(_Query,Arithmetic):
    def __init__(self,ev,file,node,lang,bits):
        super().__init__(file,None)
        _need(lang=="sql",_SHAPE)
        try:
            node = _statement(node)
        except ValueError as exc:
            _need(False,str(exc))
        _budget(node.descendant_count<=4096 and node.end_byte-node.start_byte<=262144,_LIMIT)
        _tokens(node,ev._data[file],scoped=True)
        self.owner,self.bits = node,bits
        self.history,self.calls,self.computed = [],[],{}
        self.work = 0
        self.outputs = self.layout(self.body(_parts(node)))
        self.args = [v for v,_,_ in self.outputs]

    def source(self,node):
        return None if node is None else super().source(node)

    def table(self,base,owner,names,relation):
        _need(False,"no database schema or external row values supplied")

    def execute(self,owner,*,index):
        _need(index<len(self.outputs),"missing floating projection")
        node,scope,_ = self.outputs[index]
        return self.read(node,scope,0)

    def read(self,node,scope,depth):
        self.work += 1
        _budget(self.work<=2048 and depth<=32 and node.child_count<=64,_LIMIT)
        if node not in self.computed:
            self.computed[node] = self.evaluate(node,scope,depth)
        return self.computed[node]

    def evaluate(self,node,scope,depth):
        seq = _parts(node)
        if node.type=="field":
            _need(scope and (len(seq)==1 or len(seq)==3 and seq[1].type=="." and _ref(seq[0])==scope[0]),
                  "unknown column owner")
            name = _key(seq[-1])
            _need(name in scope[1],"unknown floating column")
            value,source,_ = scope[1][name]
            return self.read(value,source,depth+1)
        if node.type=="parenthesized_expression":
            _need(len(seq)==3 and seq[0].type=="(" and seq[2].type==")",_SHAPE)
            return self.read(seq[1],scope,depth+1)
        if node.type=="cast":
            if len(seq)==3 and seq[1].type=="::":
                # Some grammar versions attach a trailing cast to a binary
                # expression rather than the right operand. Require grouping.
                value,typ = seq[0],seq[2]
                _need(value.type in ("literal","field","parenthesized_expression"),_SHAPE)
            else:
                _need(len(seq)==6 and _kinds(seq[:2])==("keyword_cast","(") and
                      seq[3].type=="keyword_as" and seq[5].type==")",_SHAPE)
                value,typ = seq[2],seq[4]
            expect = ("keyword_real",) if self.bits==32 else ("keyword_double","keyword_precision")
            _need(typ.type=="double" and _kinds(_parts(typ))==expect,_SHAPE)
            if value.type=="literal":
                _budget(value.end_byte-value.start_byte<=1200,_LIMIT)
                _need(value.text.isascii(),_SHAPE)
                token = value.text.decode("ascii")
                _need(any(c in token for c in ".eE"),_SHAPE)
                number = bv.decimal(token[1:] if token[:1] in ("-","+") else token)
                if token.startswith("-"):
                    number = -number
                result = self.emit("literal",value,number,number)
            else:
                source = self.read(value,scope,depth+1)
                result = self.emit("copy",node,source.exact,source.stored,source)
        else:
            _need(node.type=="binary_expression" and len(seq)==3 and seq[1].type in _RANK,_SHAPE)
            op = seq[1].type
            for n,x in enumerate((seq[0],seq[2])):
                if x.type=="binary_expression":
                    sub = _parts(x)
                    _need(len(sub)==3 and sub[1].type in _RANK and
                          _RANK[sub[1].type]>=_RANK[op]+n,"ambiguous arithmetic precedence")
            a,b = (self.read(x,scope,depth+1) for x in (seq[0],seq[2]))
            result = self.emit(op,node,bv.apply(op,a.exact,b.exact),bv.apply(op,a.stored,b.stored),a,b)
        _need(result.stored or self.history[-1]["rounding"]==0,
              "possible floating-point underflow")
        return result
