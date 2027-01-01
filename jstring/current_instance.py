"""Conditional direct calls on one exact Java receiver, scoped to one question."""
from .argument_sources import _at
from .decision_errors import Exhausted, Unsupported
from .direct_calls import Target, arguments, parameters
from .structure import enclosing, function_name
from .symbols import _modifiers

NOTE = ("the entry runs on an object of exactly its declaring Java class, "
        "synchronous implicit or explicit this calls on that object only")
_OBJECT = {"getClass","hashCode","equals","clone","toString","notify","notifyAll","wait","finalize"}


def _need(ok):
    if not ok:
        raise Unsupported("expected a unique direct Java instance method on the exact current object")


class Current:
    """Reuse the immutable Java index. Never cache this hypothesis as an ordinary target."""
    def __init__(self,callers,file,decl):
        _need(callers.ev.language_of(file)=="java")
        self.callers,self.file = callers,file
        self.root = callers.ev.root_of(file)
        self.index = callers.resolver._index("java")
        self.owner = self.index.owner(file,decl)
        _need(not isinstance(self.owner,str) and self.owner.node.type=="class_declaration"
              and self.owner.node.parent==self.root)
        self.methods = {}
        self.member(file,decl)

    def method(self,name):
        if name not in self.methods:
            if len(self.methods)>=64:
                raise Exhausted("current receiver method limit exceeded")
            _need(name and name not in _OBJECT)
            group = self.index.method_group(self.owner,None,name)
            _need(not isinstance(group,str) and group[0]==self.owner and len(group[1])==1)
            method, = group[1]
            if method.descendant_count>4096 or method.end_byte-method.start_byte>262144:
                raise Exhausted("current receiver declaration limit exceeded")
            _need(method.type=="method_declaration" and "static" not in _modifiers(method)
                  and b"\\u" not in method.text)
            self.methods[name] = method,parameters(method,"java")
        return self.methods[name]

    def member(self,file,decl):
        _need(file==self.file and decl and decl.type=="method_declaration"
              and decl.parent.parent==self.owner.node and self.method(function_name(decl,"java"))[0]==decl)

    def observe(self,file,node):
        # Do not cross an expression that executes later or on a different object.
        decl = enclosing(node)
        self.member(file,decl)
        current = node
        for _ in range(128):
            _need(current and current.type not in {"lambda_expression","class_body","method_reference"})
            if current==decl.child_by_field_name("body"):
                return
            current = current.parent
        raise Exhausted("current receiver expression nesting limit exceeded")

    def require_local_nodes(self,nodes):
        start,end = self.owner.node.byte_range
        for row in nodes:
            site = row["site"]
            span = site["byteOffset"]
            _need(site["file"]==self.file and start<span["start"]<span["end"]<end)

    def resolve(self,file,node):
        if file!=self.file or not (self.owner.node.start_byte<=node.start_byte
                                   and node.end_byte<=self.owner.node.end_byte):
            # Unrelated names stay subject to the snapshot's normal direct resolver.
            target = self.callers.resolver.resolve(file,node)
            _need(target.unit.parent.parent!=self.owner.node)
            return target
        self.observe(file,node)
        receiver = node.child_by_field_name("object")
        _need(receiver is None or receiver.type=="this")
        name = node.child_by_field_name("name")
        _need(name and name.type=="identifier" and name.end_byte-name.start_byte<=128)
        target,params = self.method(name.text.decode())
        actuals = arguments(node,"java")
        _need(len(actuals)==len(params))
        return Target(file,target,params,actuals)

    def evidence(self,extra,notes):
        extra.update(receiver="exact",receiverSite=_at(self.file,self.owner.node))
        notes.append(NOTE)


def valid(f,side,path):
    """Require the conditional receiver and every reported route to agree in scope."""
    from .review_inputs import _member,_site
    if "receiver" not in f:
        return "receiverSite" not in f and NOTE not in f["assumptions"]
    site = f.get("receiverSite")
    if (f["receiver"]!="exact" or NOTE not in f["assumptions"] or side.get("language")!="java"
            or not _site(site) or site["file"]!=path or
            not _member(site,dict(file=path,line=side.get("line"),byteOffset=side.get("byteOffset")))):
        return False
    if f.get("kind")=="call-contexts":
        return (_member(site,f.get("target")) and all(
            _member(site,row["declaration"]) and all(_member(site,p) for p in row["calls"])
            for row in f["evidence"]))
    return _member(site,f.get("entry")) and all(_member(site,n.get("site")) for n in f["nodes"])
