"""Resolve only resources embedded in one explicitly declared 2020-12 document."""
from __future__ import annotations

import re
from urllib.parse import unquote, urljoin

from .shape_schema import DEPTH, GROUPS, SINGLE, limit, need

_NAME = re.compile(r"[A-Za-z_][A-Za-z_0-9.-]*")
_PATH = re.compile(r"[A-Za-z0-9./_~-]+")
_ORIGIN = re.compile(r"(https?)://([A-Za-z0-9.-]+)(?::([0-9]{1,5}))?(/[a-zA-Z0-9./_~-]*)?")
_FRAGMENT = re.compile(r"[a-zA-Z0-9._~!$&'()*+,;=:@/?%-]*")
_MAP = ("$defs","properties","patternProperties","dependentSchemas")
_REFS = ("$ref","$dynamicRef")
_ANCHORS = ("$anchor","$dynamicAnchor")


def _uri(base,part):
    """Small hierarchical URI subset. No query, credentials, escapes or retrieval."""
    if not part:
        return base
    limit(len(part)<=2048)
    if _PATH.fullmatch(part) and "//" not in part:
        need(base,"relative resource without a base")
        part = urljoin(base,part)
    match = _ORIGIN.fullmatch(part)
    need(match,"unsupported schema identifier")
    scheme,host,port,path = match.groups()
    path = path or "/"
    need(not host.startswith(".") and ".." not in host and "//" not in path
         and not {".",".."}.intersection(path.split("/")))
    if port:
        need(0<int(port)<65536)
        port = str(int(port))
    if port==("80" if scheme=="http" else "443"):
        port = None
    return scheme+"://"+host.lower()+(":"+port if port else "")+path


def _fragment(text):
    need(_FRAGMENT.fullmatch(text) and not re.search(r"%(?![0-9A-Fa-f]{2})",text))
    if "%" in text:
        try:
            text = unquote(text,errors="strict")
        except UnicodeDecodeError:
            need(False,"invalid UTF-8 fragment")
    if not text or not text.startswith("/"):
        return text
    need(not re.search(r"~(?![01])",text))
    items = text[1:].split("/")
    limit(len(items)<=2*DEPTH)
    return tuple(item.replace("~1","/").replace("~0","~") for item in items)


class _Resource:
    def __init__(self,uri,label,path,canonical):
        self.uri,self.label = uri,label
        self.path,self.canonical = path,canonical
        self.names,self.dynamic = {},{}


class Document:
    """Index schema locations only. Rebuild the same graph from anonymous evidence."""

    def __init__(self,raw,root,fields,domain,replay):
        self.replay = replay
        self.resources,self.locations,self.scopes = {},{},{}
        self.anchors,self.pending,self.labels = {},[],set()
        self.links,self.late = {},{}
        self.fields,self.patterns = fields,domain.patterns
        self.index(raw,root,(),(),None)
        for node,scope,key,uri in self.pending:
            self.bind(node,scope,key,uri)
        if replay:
            need(self.labels=={"r"+str(i) for i in range(len(self.labels))})
            need(set(self.anchors)=={"a"+str(i) for i in range(len(self.anchors))})
        self._descent()

    def resource(self,raw,out,path,canonical,parent):
        name = raw.get("$id","")
        need(type(name) is str and ("$id" not in raw or name))
        limit(len(self.resources)<64)
        if self.replay:
            need(re.fullmatch(r"r[0-9]{1,2}",name))
            uri = label = name
        else:
            uri = _uri(parent.uri if parent else "",name.removesuffix("#"))
            label = "r"+str(len(self.resources))
        need(uri not in self.resources,"duplicate schema resource")
        scope = _Resource(uri,label,path,canonical)
        self.labels.add(label)
        self.resources[uri] = scope
        out["$id"] = label
        return scope

    def index(self,raw,out,path,canonical,scope):
        self.locations[path] = canonical,out
        if type(out) is bool:
            return
        if scope is None or "$id" in raw:
            scope = self.resource(raw,out,path,canonical,scope)
        self.scopes[id(out)] = scope
        for key in _ANCHORS:
            if key in raw:
                name = raw[key]
                need(type(name) is str and _NAME.fullmatch(name) and name not in scope.names,
                     "invalid or ambiguous schema anchor")
                label = self.anchors.setdefault(name,name if self.replay else "a"+str(len(self.anchors)))
                out[key] = label
                scope.names[name] = out
                if key=="$dynamicAnchor":
                    scope.dynamic[label] = out
        for key in _REFS:
            if key in raw:
                self.pending.append((out,scope,key,raw[key]))
        # Traverse in the same order as lowering, including lexically sorted map keys.
        for key in sorted(raw):
            value = raw[key]
            if key in _MAP:
                for i,k in enumerate(sorted(value)):
                    if self.replay:
                        slot = k
                    elif key=="$defs":
                        slot = "d"+str(i)
                    elif key=="patternProperties":
                        slot = self.patterns.names[k]
                    else:
                        slot = self.fields[k]
                    self.index(value[k],out[key][slot],path+(key,k),canonical+(key,slot),scope)
            elif key in GROUPS:
                for i,child in enumerate(value):
                    suffix = key,str(i)
                    self.index(child,out[key][i],path+suffix,canonical+suffix,scope)
            elif key in SINGLE:
                self.index(value,out[key],path+(key,),canonical+(key,),scope)

    def bind(self,node,scope,key,uri):
        need(type(uri) is str)
        base,_,fragment = uri.partition("#")
        resource = self.resources.get(base if self.replay else _uri(scope.uri,base))
        need(resource is not None,"schema resource is not in this document")
        token = _fragment(fragment)
        if not token:
            address = ""
            target = self.locations[resource.path][1]
        elif type(token) is tuple:
            location = resource.path+token
            need(location in self.locations,"missing schema position")
            normalized,target = self.locations[location]
            address = "/"+"/".join(normalized[len(resource.canonical):])
        else:
            need(token in resource.names,"unknown schema anchor")
            address = self.anchors[token]
            target = resource.names[token]
        ref = resource.label+"#"+address
        node[key] = ref
        self.links[ref] = target
        if key=="$dynamicRef" and address in resource.dynamic:
            self.late[ref] = address

    def _descent(self):
        """Every cycle must consume a proper child, including possible dynamic targets."""
        done,active = {},set()

        def siblings(rule):
            for key,v in rule.items():
                if key in _REFS:
                    if key=="$dynamicRef" and v in self.late:
                        label = self.late[v]
                        for scope in self.resources.values():
                            if label in scope.dynamic:
                                yield scope.dynamic[label]
                    else:
                        yield self.links[v]
                elif key in ("anyOf","oneOf","allOf"):
                    yield from v
                elif key=="dependentSchemas":
                    yield from v.values()
                elif key in ("not","if","then","else"):
                    yield v

        def visit(rule,level):
            limit(level<=DEPTH)
            if type(rule) is bool:
                return 0
            index = id(rule)
            need(index not in active,"schema cycle without structural descent")
            if index not in done:
                active.add(index)
                n = max((1+visit(t,level+1) for t in siblings(rule)),default=0)
                active.remove(index)
                limit(n<=DEPTH)
                done[index] = n
            return done[index]

        for _,target in self.locations.values():
            visit(target,0)

    def resolve(self,ref,stack):
        if ref in self.late:
            name = self.late[ref]
            for scope in stack:
                if name in scope.dynamic:
                    return scope.dynamic[name]
        return self.links[ref]

    def scoped(self,visit,stack):
        def frame(rule,value,marks=None):
            if type(rule) is bool:
                return visit(rule,value,marks)
            scope = self.scopes[id(rule)]
            if stack and stack[-1] is scope:
                return visit(rule,value,marks)
            limit(len(stack)<128)
            stack.append(scope)
            try:
                return visit(rule,value,marks)
            finally:
                stack.pop()
        return frame
