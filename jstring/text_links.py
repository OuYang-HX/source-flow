"""Link a selected text expression to supplied direct callers and return helpers."""
from .callers import Incoming
from .direct_calls import Target, parameters
from .name_checks import _ECMA, _name
from .range_program import limit, need
from .range_python_links import Book as PythonBook
from .range_reverse import Index
from .shape_schema import digest


NOTE = "ordinary text concatenation, synchronous single-return helpers in linked sources, no loading effects"


class _Python(PythonBook):
    annotations = (b"str",)

    def signature(self, stmt, result):
        from .ticket_returns import _header
        kind = result.text if result and result.text in self.annotations else b"str"
        _header(stmt,"python",procedure=bool(result and result.text==b"None"),scalar=kind)
        for arg in parameters(stmt,"python"):
            annotation = arg.parent.child_by_field_name("type")
            need(not annotation or annotation.text in self.annotations,"expected plain text parameters")


class _MixedPython(_Python):
    annotations = (b"str",b"bool")


class Links:
    def __init__(self,callers,file,unit,*,flags=False,accumulators=False):
        lang = unit.lang
        self.callers = callers
        limit(len(callers.ev.files())<=4096)
        if lang=="java":
            from .range_java_links import Book
        elif lang in _ECMA:
            from .range_ecma_links import Book
        elif lang=="python":
            Book = _MixedPython if flags else _Python
        elif lang=="go" and accumulators:
            from .range_go_links import BuilderBook as Book
        elif lang=="go":
            from .range_go_links import Book
        elif lang in ("c","cpp"):
            from .native_text_links import CText as Book
        elif lang=="rust":
            from .range_rust_links import Book
        else:
            need(False,"snapshot text links unavailable for this language")
        self.index = Index(callers.ev,file,lang,unit.node,Book)
        self.check_owner(unit.node)

    def check_owner(self,fn):
        limit(fn.descendant_count<=4096)
        if self.index.lang=="java":
            need(fn.child(0).type=="modifiers" and any(x.type=="static" for x in fn.child(0).children)
                 and b"\\u" not in fn.text,"expected ordinary static text methods")
        elif self.index.lang in _ECMA:
            need(not any(c.type in ("async","*") for c in fn.children),"expected synchronous text helpers")
        elif self.index.lang=="go":
            self.callers.resolver.types._go_builtin(self.index.files[fn],"string")

    def resolve(self,owner,call,*,incoming=False):
        lang = owner.lang
        self.check_owner(owner.node)
        need(not owner.bindings.issues,"ambiguous text scope")
        reference = (call.child_by_field_name("object") if lang=="java" else
                     call.child_by_field_name("function"))
        if lang=="python" and reference and reference.type=="attribute":
            reference = reference.child_by_field_name("object")
        if lang=="rust" and reference and reference.type=="scoped_identifier":
            reference = reference.child_by_field_name("path")
        if reference:
            _name(reference)
            need(not owner.bindings.declaration(reference),"shadowed helper or class")
        if lang in ("c","cpp") and not incoming:
            fn,_,args = self.index.book.resolve(owner.node,call,{})
        else:
            fn,_,args = self.index.resolve(owner.node,call,{})
        self.check_owner(fn)
        params = parameters(fn,lang)
        need(len(params)==len(args),"wrong positional text arity")
        return Target(self.index.files[fn],fn,params,args)

    def entry(self,file,name):
        items = [fn for fn,key in self.index.names.items()
                 if key==name and self.index.files[fn]==file]
        need(len(items)==1,"missing or ambiguous text entry")
        self.check_owner(items[0])
        return items[0]

    def closed_path(self,unit,entry):
        """Require a concrete named path even if no input survives a constant return."""
        from .arguments import _at
        seen,sites = set(),[]
        while unit.node!=entry:
            need(unit.node not in seen,"recursive text path")
            seen.add(unit.node)
            limit(len(seen)<=6)
            parents = tuple(self.incoming(unit))
            need(len(parents)==1,"expected one path from the named entry to the closed result")
            edge, = parents
            sites.append(dict(owner=_at(edge.file,edge.owner),call=_at(edge.file,edge.site),
                              target=_at(edge.target.file,unit.node)))
            unit = self.callers.unit_for(edge.owner,unit.lang)
        return sites

    def identity(self,fn):
        return digest([self.index.files[fn],self.index.names[fn],len(parameters(fn,self.index.lang))])

    def route(self,edge):
        return dict(caller=self.identity(edge.owner),callee=self.identity(edge.target.unit))

    def incoming(self,unit):
        for fn,site in self.index.incoming(unit.node):
            owner = self.callers.unit_for(fn,unit.lang)
            yield Incoming(self.index.files[fn],fn,site,self.resolve(owner,site,incoming=True))


def tag(f):
    base = _core_tag(f)
    if "storage" in f or "writes" in f:
        base = digest([base,f.get("returns"),f.get("storage"),f.get("writes")])
    if "observer" in f:
        return digest([base,f.get("receiver"),f.get("receiverSite"),f["observer"]])
    return base


def _core_tag(f):
    if f["kind"]=="argument-language":
        fields = ("scope","linkage","selection","comparison","nodes","invocations","openParameters",
                  "indexUsed","policy","inputMask","entry","parameters","entryPath","roots","proof","guards",
                  "inputs","origins","variableMasks","jointOnly")
        if "flags" in f:
            fields += ("flags","booleanMask")
        if "compositions" in f:
            fields += ("compositions",)
        return digest([f.get(k) for k in fields])
    return digest([f[k] for k in ("scope","linkage","returns","selection","comparison","nodes",
                                   "invocations","openParameters","indexUsed")])


def verified(f):
    """Check the file and frame transitions before deferring a closed graph."""
    from .review_inputs import _member, _site
    from .native_text_links import NOTE as NATIVE
    from .range_links import path
    try:
        need(f["scope"]=="snapshot-return-components" and f["linkage"]=="snapshot"
             and (f["kind"]=="argument-language" or f["returns"]=="text")
             and any(s in f["assumptions"] for s in (NOTE,NATIVE))
             and f["linkTag"]==tag(f))
        if "storage" in f or "writes" in f:
            from .accumulator_origins import NOTE as LOCAL, assumption
            from .accumulator_writes import NOTE as WRITERS
            if f.get("writes")=="snapshot":
                from .accumulator_writes import SNAPSHOT as WRITERS
            need(f.get("storage")=="accumulators" and f.get("returns")=="text"
                 and f.get("writes") in ("local","snapshot") and WRITERS in f["assumptions"]
                 and (LOCAL in f["assumptions"])!=(assumption("go") in f["assumptions"]))
        if {"receiver","receiverSite","observer"} & f.keys():
            from .text_targets import validate
            validate(f)
        if "entryPath" in f:
            route = f["entryPath"]
            need(f["kind"]=="argument-language" and type(route) is list and 1<=len(route)<=6
                 and f["openParameters"]==0 and f["usedMask"]==0)
            expected = f["entry"]
            for edge in reversed(route):
                need(edge["owner"]==expected and _member(edge["owner"],edge["call"]) and _site(edge["target"]))
                expected = edge["target"]
            need(_member(expected,f["site"]))
        import re
        rows = f["nodes"]
        routes = {}
        for i,row in enumerate(rows):
            site,kind = row["site"],row["kind"]
            path(site["file"])
            if "frame" in row:
                frame = row["frame"]
                need(type(frame) is int and 0<=frame<i)
                parent = rows[frame]
                need(parent["kind"]=="call-return" and _member(parent["target"],site))
            linked_write = kind=="text-join" and f.get("writes")=="snapshot"
            if linked_write:
                from .accumulator_origins import verify, assumption
                need(verify(row,row["edges"],site["file"],go=assumption("go") in f["assumptions"],
                            writers=True,linked_nodes=rows))
                for event in row["storageEvents"]:
                    for step in event.get("path",[]):
                        path(step["target"]["file"])
            for edge in row.get("edges",()):
                child = rows[edge["to"]]
                if "definition" in edge:
                    need(edge["definition"]["file"]==site["file"])
                if kind=="call-return":
                    need(_site(row["target"]) and _member(row["target"],row["returned"])
                         and child["site"]==row["returned"] and child.get("frame")==i)
                elif kind=="return-argument":
                    need("frame" in row and _member(parent["target"],row["formal"])
                         and _member(parent["site"],row["argument"]) and child["site"]==row["argument"]
                         and child.get("frame")==parent.get("frame"))
                elif kind=="incoming-parameter":
                    need(_member(edge["call"],child["site"]) and "frame" not in row)
                    chain = (edge["caller"],edge["callee"])
                    need(all(type(s) is str and re.fullmatch("[a-f0-9]{64}",s) for s in chain)
                         and routes.setdefault(edge["invocation"],chain)==chain)
                elif linked_write and child["site"]["file"]!=site["file"]:
                    # A foreign leaf must belong to this exact helper event.
                    need(child["kind"]=="literal" and any(
                        event["action"]=="writer" and event["identity"]==row["identity"]
                        and event["site"]==edge.get("definition") for event in row["storageEvents"]))
                else:
                    need(row.get("frame")==child.get("frame") and child["site"]["file"]==site["file"])
        return True
    except (AttributeError,KeyError,IndexError,ValueError,TypeError,RecursionError):
        return False
