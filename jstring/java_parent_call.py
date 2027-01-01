"""Which Boolean rows can leave an override without entering its parent method?"""
from .arguments import _at
from .class_hierarchy import _limit, _need
from .decision_errors import Unsupported
from .direct_calls import Unresolved
from .event_order import _Unknown
from .guarded_events import _condition, _formals
from .java_ancestry import _IDENTIFIER, _tag
from .model import children
from .predicates import parts
from .symbols import _modifiers

NOTE = ("public void override with immutable Boolean parameters, parent calls return normally, "
        "all normal exits require at least one call to the nearest parent implementation")
_SIGNATURE = "expected one public instance method with the declared Boolean signature"
_SHAPE = "expected blocks, Boolean choices, parent calls or void returns"


def bind(obj):
    from .contracts import _require
    method = obj["method"]
    _require(type(method) is str and _IDENTIFIER.fullmatch(method),"expected an ordinary method name")
    _require(type(obj["arity"]) is int and 0<=obj["arity"]<=6,"expected zero to six Boolean parameters")


def _method(d,name,arity,*,ancestor):
    body = d.node.child_by_field_name("body")
    _limit(body.named_child_count<=512)
    matches = [n for n in children(body) if n.type=="method_declaration" and
               n.child_by_field_name("name").text==name]
    if not matches:
        return None
    _need(len(matches)==1,"ambiguous overloads of the required method")
    method = matches[0]
    _limit(method.descendant_count<=2048 and method.end_byte-method.start_byte<=65536)
    flags = _modifiers(method)
    allowed = {"public","marker_annotation","final"}
    typ = method.child_by_field_name("type")
    _need("public" in flags and flags<=allowed and (not ancestor or "final" not in flags)
          and typ and typ.type=="void_type" and method.child_by_field_name("body")
          and not method.child_by_field_name("type_parameters")
          and not any(c.type in {"throws","dimensions"} for c in children(method)),_SIGNATURE)
    params = children(method.child_by_field_name("parameters"))
    _need(len(params)==arity and all(p.type=="formal_parameter" and p.child_by_field_name("type")
          and p.child_by_field_name("type").text==b"boolean" and not p.child_by_field_name("dimensions")
          for p in params),_SIGNATURE)
    return method


class Paths:
    """A bit can leave the live mask only by returning, never by a merge."""

    def __init__(self,view,d,method,name,arity):
        self.file,self.name = d.file,name
        self.unit = view._unit(method,"java")
        slots = _formals(view._ensure_flow(),d.file,self.unit)
        _need(len(slots)==arity,_SIGNATURE)
        self.inputs = 1<<arity
        self.full = (1<<self.inputs)-1
        self.masks = {slot:sum(1<<i for i in range(self.inputs) if i>>bit&1)
                      for bit,slot in enumerate(reversed(slots))}
        self.calls,self.returns = [],[]
        self.steps = 0

    def expression(self,expr):
        return _condition(expr,self.unit,self.masks,self.full)

    def bits(self,mask):
        return [i for i in range(self.inputs) if mask>>i&1]

    def walk(self,n,live,depth=0):
        self.steps += 1
        _limit(depth<=32 and self.steps<=256)
        if n.type=="block":
            for stmt in children(n):
                live = self.walk(stmt,live,depth+1)
            return live
        if n.type==";":
            return live
        if n.type=="return_statement":
            _need(not children(n),_SHAPE)
            self.returns.append(dict(site=_at(self.file,n),rows=self.bits(live)))
            return 0
        if n.type=="if_statement":
            cond = self.expression(n.child_by_field_name("condition"))
            yes = live&cond
            no = live^yes
            yes = self.walk(n.child_by_field_name("consequence"),yes,depth+1)
            other = n.child_by_field_name("alternative")
            if other:
                no = self.walk(other,no,depth+1)
            return yes|no
        stmts = children(n)
        _need(n.type=="expression_statement" and len(stmts)==1 and stmts[0].type=="method_invocation",_SHAPE)
        call = stmts[0]
        tokens = parts(call)
        _need([p.type for p in tokens]==["super",".","identifier","argument_list"]
              and tokens[2].text==self.name,"expected a direct call to the required parent method")
        args = children(tokens[-1])
        _need(len(args)==len(self.masks),_SIGNATURE)
        for arg in args:
            self.expression(arg)
        _limit(len(self.calls)<64)
        self.calls.append(dict(site=_at(self.file,call),rows=self.bits(live)))
        return live


def observe(view,nodes,base,contract):
    name,arity = contract["method"].encode(),contract["arity"]
    target = None
    for i,(d,_) in enumerate(nodes[1:],1):
        parent = _method(d,name,arity,ancestor=True)
        if parent and target is None:
            target = i,_at(d.file,parent)
        if d==base:
            _need(parent is not None,"required base does not declare the supplied method")
            break
    _need(target is not None,_SIGNATURE)
    selected = nodes[0][0]
    method = _method(selected,name,arity,ancestor=False)
    k = 1<<arity
    result = dict(methodTag=_tag(contract["method"]),arity=arity,inputs=k,ancestor=target[0],target=target[1])
    if method is None:
        return dict(result,override=None,calls=[],returns=[],fallthrough=[],missing=list(range(k)))
    try:
        paths = Paths(view,selected,method,name,arity)
        remaining = paths.walk(method.child_by_field_name("body"),paths.full)
    except (_Unknown,Unresolved) as exc:
        raise Unsupported(str(exc) or _SIGNATURE) from None
    visited = {i for c in paths.calls for i in c["rows"]}
    return dict(result,override=_at(selected.file,method),calls=paths.calls,returns=paths.returns,
                fallthrough=paths.bits(remaining),missing=[i for i in range(k) if i not in visited])


def verify(f):
    """Check disjoint exits and reconstruct coverage without storing Boolean source text."""
    from .review_inputs import _member
    from .review_queue import _clear
    h = f.get("hook")
    if (not _clear(h) or type(h.get("arity")) is not int or not 0<=h["arity"]<=6
            or type(h.get("inputs")) is not int or h["inputs"]!=1<<h["arity"]
            or type(h.get("methodTag")) is not str or len(h["methodTag"])!=64
            or type(h.get("ancestor")) is not int or not 1<=h["ancestor"]<len(f["chain"])
            or not _member(f["chain"][h["ancestor"]]["site"],h.get("target"))
            or not _member(f["site"],h.get("override")) or h.get("missing")!=[]
            or type(h.get("calls")) is not list or not 1<=len(h["calls"])<=64
            or type(h.get("returns")) is not list or len(h["returns"])>256):
        return False
    n = h["inputs"]

    def rows(a):
        return (type(a) is list and len(a)<=n and all(type(i) is int and 0<=i<n for i in a)
                and a==sorted(set(a)))

    if not rows(h.get("fallthrough")):
        return False
    used,exited = set(),set(h["fallthrough"])
    for marks,exits in ((h["calls"],False),(h["returns"],True)):
        end = -1
        for mark in marks:
            if (not _clear(mark) or not _member(h["override"],mark.get("site"))
                    or mark["site"]["byteOffset"]["start"]<end or not rows(mark.get("rows"))):
                return False
            end = mark["site"]["byteOffset"]["end"]
            if exits:
                if not exited.isdisjoint(mark["rows"]):
                    return False
                exited.update(mark["rows"])
            else:
                used.update(mark["rows"])
    return len(exited)==len(used)==n
