"""Demand-driven direct callers among the supplied integer procedure declarations."""
from posixpath import dirname, basename

from .argument_sources import _CALL
from .model import children
from .name_checks import _ECMA
from .range_links import path
from .range_program import limit, need
from .structure import function_name


def _root(ev,file):
    root = ev.root_of(file)
    need(root and not root.has_error,"incomplete source in caller scope")
    limit(root.end_byte<=262144 and root.descendant_count<=8192)
    return root


def _crate(ev,file):
    folder = dirname(dirname(file)) if basename(file)=="mod.rs" else dirname(file)
    roots = [s for s in ev.files() if dirname(s)==folder and basename(s) in ("main.rs","lib.rs")]
    need(len(roots)==1,"expected a unique Rust crate root")
    root = roots[0]
    owner = next((s for s in children(_root(ev,root)) if s.type=="function_item"),None)
    need(owner,"missing Rust entry procedures")
    return root,owner


def _units(ev,file,lang,book):
    if lang in ("c","cpp") or lang=="rust" or lang=="go":
        if lang=="rust":
            return list(book.files)
        if lang=="go":
            return list(book._files)
        return list(book.owners)
    # Java declarations are package scoped. Supported script imports are
    # restricted to sibling files. Do not follow paths outside the snapshot.
    files = sorted(f for f in ev.files() if ev.language_of(f)==lang
                   and (lang=="java" or dirname(f)==dirname(file)))
    limit(len(files)<=32)
    if lang=="java":
        result = []
        for key in files:
            root = _root(ev,key)
            cls = children(root)
            need(cls and cls[-1].type=="class_declaration","unsupported Java caller scope")
            methods = children(cls[-1].child_by_field_name("body"))
            if methods:
                book._owner(methods[0])
                result.extend(methods)
        return result
    if lang=="python":
        for key in files:
            book._load(key)
        return list(book.locations)
    need(lang in _ECMA)
    for key in files:
        book._load(key,0)
    return list(book.owners)


def _site(part,lang):
    """Recognize only a name in callee position, possibly with a qualifier."""
    parent = part.parent
    if lang=="python" and parent.type=="attribute" and parent.child_by_field_name("attribute")==part:
        part,parent = parent,parent.parent
    if lang=="rust" and parent.type=="scoped_identifier" and parent.child_by_field_name("name")==part:
        part,parent = parent,parent.parent
    need(parent.type in _CALL and part in (parent.child_by_field_name("function"),
                                          parent.child_by_field_name("name")),
         "indirect use or shadowed incoming name")
    return parent


class Index:
    def __init__(self,ev,file,lang,owner,adapter):
        self.lang = lang
        start,fn = _crate(ev,file) if lang=="rust" else (file,owner)
        book = self.book = adapter(ev,start,fn)
        functions = _units(ev,file,lang,book)
        limit(len(functions)<=128)
        need(owner in functions and book.file_of(owner)==file,"unknown selected declaration")
        self.files = {f:path(book.file_of(f)) for f in functions}
        self.names = {}
        self.uses = {}
        self.aliases = {}
        self.cache = {}
        for fn in sorted(functions,key=lambda f:(self.files[f],f.start_byte)):
            name = function_name(fn,lang)
            need(name and name.isascii() and name.isidentifier(),"unsupported caller declaration")
            self.names[fn] = name
        for key in set(self.files.values()):
            if lang=="python":
                scope = book.modules[key]
            elif lang in _ECMA:
                scope = book.scopes[key][0]
            elif lang=="rust":
                scope = book.scopes[key]
            else:
                continue
            for name,target in scope.items():
                if target in self.files:
                    self.aliases.setdefault(target,set()).add((key,name))
        remaining = 65536
        for fn in self.names:
            body = fn.child_by_field_name("body")
            need(body,"missing caller body")
            remaining -= body.descendant_count
            limit(remaining>=0)
            pending = [body]
            while pending:
                item = pending.pop()
                if item.type in ("identifier","field_identifier","property_identifier"):
                    need(item.text.isascii() and b"\\" not in item.text,"uncertain binding spelling")
                    self.uses.setdefault(item.text,[]).append((fn,item))
                pending.extend(reversed(children(item)))

    def resolve(self,owner,node,ids):
        if self.lang in ("c","cpp"):
            return self.book.resolve(owner,node,ids,procedure=True)
        return self.book.resolve(owner,node,ids)

    def incoming(self,target,*,returns=False):
        cache_key = target,returns
        if cache_key not in self.cache:
            plain = self.names[target].encode()
            keys = {(None,plain)} | {(f,n) for f,n in self.aliases.get(target,()) if n!=plain}
            edges = []
            for file,key in keys:
                for owner,part in self.uses.get(key,()):
                    if file is not None and self.files[owner]!=file:
                        continue
                    site = _site(part,self.lang)
                    if returns and self.lang in ("c","cpp"):
                        fn,_,_ = self.book.resolve(owner,site,{})
                    else:
                        fn,_,_ = self.resolve(owner,site,{})
                    if fn==target:
                        edges.append((owner,site))
                        limit(len(edges)<=8)
            edges.sort(key=lambda pair:(self.files[pair[0]],pair[1].start_byte))
            self.cache[cache_key] = edges
        return self.cache[cache_key]

    def paths(self,owner):
        paths = []

        def walk(target,parents,tail):
            limit(len(tail)<=6)
            need(target not in parents,"recursive caller path")
            inputs = self.incoming(target)
            if not inputs:
                need(tail,"no confirmed incoming call in the selected snapshot")
                paths.append(tail)
                limit(len(paths)<=8)
                return
            for fn,site in inputs:
                walk(fn,(*parents,target),[(fn,site),*tail])

        walk(owner,(),[])
        return paths

    def edge(self,caller,target):
        return dict(sourceFile=self.files[caller],targetFile=self.files[target],
                    sourceName=self.names[caller],targetName=self.names[target])
