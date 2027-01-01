"""Finite Java allocation closure with distinct construction and default data edges."""
from collections import deque
from dataclasses import dataclass

from . import serial_fields as serial
from .arguments import _at
from .class_hierarchy import _need, _limit
from .decision_errors import Exhausted, Unsupported
from .java_ancestry import headers
from .predicates import parts
from .shape_paths import _Java, Run, _direct
from .shape_layout import name
from .symbols import _DECLARATIONS, _modifiers
from .model import children


@dataclass(frozen=True)
class Allocation:
    index: int
    site: dict


def _target(index,owner,name):
    path,_ = index.lookup(owner,name)
    d = index.one(path)
    _need(d.package==owner.package or "public" in _modifiers(d.node),"inaccessible constructed class")
    return d


class Graph:
    def __init__(self,view):
        self.view = view
        self.rows,self.ids = [],{}
        self.fields = 0
        self.contexts = {}

    def add(self,index,d):
        key = d.qualified
        if key in self.ids:
            return self.ids[key]
        _limit(len(self.rows)<32 and d.node.descendant_count<=4096
               and d.node.end_byte-d.node.start_byte<=65536)
        imports = index.unit(d)
        _need("java" not in imports and d.package+"java" not in index.by_name
              and "java.io.Serializable" not in index.by_name and "java.lang.String" not in index.by_name
              and d.package+"String" not in index.by_name and imports.get("String","java.lang.String")=="java.lang.String",
              "uncertain Java library type identity")
        imported = imports.get("Serializable")=="java.io.Serializable"
        try:
            _,cls = serial._class(d.file,d.node,imported)
        except serial._Unknown as exc:
            if str(exc)==serial._LIMIT:
                raise Exhausted(str(exc)) from None
            raise Unsupported(str(exc) or "unknown field layout") from None
        i = self.ids[key] = len(self.rows)
        result = dict(site=_at(d.file,d.node),marked=cls.marked,fields=[])
        self.rows.append(result)
        self.fields += len(cls.fields)
        _limit(self.fields<=128)
        for f in cls.fields:
            edge = dict(site=_at(d.file,f.name),storage=f.storage,kind=f.kind)
            if f.target is not None:
                target = _target(index,d,f.target.decode())
                edge["to"] = self.add(index,target)
            result["fields"].append(edge)
        return i

    def owner(self,frame):
        stamp = frame.file,frame.unit
        if stamp not in self.contexts:
            index = headers(self.view)
            owner = frame.unit.parent.parent
            key = index.by_node.get((frame.file,owner))
            _need(key is not None,"expected a top-level declaring class")
            body = owner.child_by_field_name("body")
            _limit(body.named_child_count<=512)
            _need(not any(n.type in _DECLARATIONS for n in children(body))
                  and not any(n.type in {"type_parameters","superclass","super_interfaces"} for n in children(owner))
                  and not frame.unit.child_by_field_name("type_parameters"),
                  "possible shadowed allocation type")
            self.contexts[stamp] = index.one(key)
        return self.contexts[stamp]

    def create(self,frame,n):
        seq = parts(n)
        _need(len(seq)==3 and seq[0].type=="new" and seq[1].type in ("type_identifier","scoped_type_identifier")
              and seq[2].type=="argument_list" and len(parts(seq[2]))==2,
              "expected an ordinary zero-argument allocation")
        _limit(seq[1].end_byte-seq[1].start_byte<=512)
        index = headers(self.view)
        _need(seq[1].text.isascii(),"expected an ordinary allocated type name")
        target = _target(index,self.owner(frame),seq[1].text.decode())
        return Allocation(self.add(index,target),_at(frame.file,n))


class _Reader(_Java):
    def statement(self,stmt):
        if stmt.type=="local_variable_declaration":
            decls = parts(stmt)
            if decls[0].type=="modifiers" and decls[0].text==b"final":
                decls = decls[1:]
            if (len(decls)==3 and decls[0].type in {"type_identifier","scoped_type_identifier"}
                    and decls[0].text not in {b"var",b"Object",b"String"}
                    and decls[1].type=="variable_declarator"):
                # Follow the allocated object, never the declared type alone.
                raw = parts(decls[1])
                _need(len(raw)==3 and raw[1].type=="=","expected one object initializer")
                value = self.value(raw[2],0)
                _need(value is None or isinstance(value,Allocation),"expected an initialized object")
                self.define(name(raw[0]),value)
                return
        super().statement(stmt)

    def _create(self,node):
        return self.frame.run.graph.create(self.frame,node)

    def _call(self,node,depth):
        raise Unsupported("unmodeled object call")


class ObjectRun(Run):
    java_reader = _Reader

    @staticmethod
    def accept_site(site,lang):
        if _direct(site,lang):
            return True
        receiver = site.child_by_field_name("object")
        return (site.type=="method_invocation" and receiver is not None and receiver.type=="identifier"
                and len(children(site))==3)

    def __init__(self,view,file,site,contract):
        super().__init__(view,file,site,"java",contract)
        self.graph = Graph(view)


def construction(rows):
    """An ignored edge still has an initializer. Reject cyclic construction."""
    active,done = set(),set()

    def visit(i):
        _need(i not in active,"cyclic field initialization")
        if i in done:
            return
        active.add(i)
        for f in rows[i]["fields"]:
            if f["kind"]=="object":
                visit(f["to"])
        active.remove(i)
        done.add(i)

    for i in range(len(rows)):
        visit(i)


def witness(rows,root):
    """Find one shortest path that crosses only stored edges."""
    queue,seen = deque([(root,[])]),{root}
    while queue:
        i,path = queue.popleft()
        row = rows[i]
        if not row["marked"]:
            return [*path,row["site"]]
        for edge in row["fields"]:
            if edge["storage"]=="default" and edge["kind"]=="object" and edge["to"] not in seen:
                seen.add(edge["to"])
                queue.append((edge["to"],[*path,edge["site"]]))
    return []
