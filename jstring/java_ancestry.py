"""Resolve only a requested chain of plain top-level Java declarations."""
from dataclasses import dataclass
from hashlib import sha256
import json
import re

from .arguments import _at
from .class_hierarchy import _limit, _need, unknown
from .decision_errors import Exhausted, Unsupported
from .model import children
from .symbols import _DECLARATIONS, _modifiers, _path

MODELS = ("ancestry","privateFields","parentCall")
_IDENTIFIER = re.compile(r"[A-Za-z_$][A-Za-z_$0-9]{0,127}")
_NAME = re.compile(r"[A-Za-z_$][A-Za-z_$0-9]{0,127}(?:\.[A-Za-z_$][A-Za-z_$0-9]{0,127}){0,15}")
_COMMON = ["explicit top-level Java superclass declarations within the supplied snapshot",
           "ordinary packages and single-type imports, no code generation or unnamed implicit parent"]
_FIELDS = "only fields declared by this strict descendant, including static declarations"
_DEPTH = 64


def _tag(x):
    return sha256(json.dumps(x,sort_keys=True,separators=(",",":")).encode()).hexdigest()


def _simple(node):
    _need(node and len(node.text)<=128 and node.text.isascii(),"expected a simple Java type name")
    name = node.text.decode()
    _need(_IDENTIFIER.fullmatch(name),"expected a simple Java type name")
    return name


def _qualified(node):
    _limit(node.end_byte-node.start_byte<=1024 and node.descendant_count<=96)
    names = children(node)
    _need(len(names)==1 and names[0].type in ("identifier","scoped_identifier"),
          "expected an ordinary package or a single-type import")
    result = _path(node)
    _need(len(result)<=512 and _NAME.fullmatch(result),"unsupported package spelling")
    return result


def bind(obj):
    from .contracts import _shape, _require
    if obj["model"]=="parentCall":
        from .java_parent_call import bind as bind_hook
        _shape(obj,"model","base","method","arity")
        bind_hook(obj)
    else:
        _shape(obj,"model","base")
    _require(type(obj["base"]) is str and len(obj["base"])<=512 and _NAME.fullmatch(obj["base"]),
             "expected a simple or package-qualified base class")
    return dict(obj)


@dataclass(frozen=True)
class Decl:
    file: str
    package: str
    name: str
    node: object

    @property
    def qualified(self):
        return self.package+self.name


class Headers:
    """Index only names. Do not inspect method bodies or build project call graphs."""

    def __init__(self,ev):
        self.by_name,self.by_node,self.imports,self.parents = {},{},{},{}
        _limit(len(ev._languages)<=8192)
        _need(not any(ev.language_of(p)=="java" for p in ev._errors),"incomplete Java snapshot")
        files = entries = size = 0
        for file,root in ev._roots.items():
            if ev.language_of(file)!="java":
                continue
            files += 1
            entries += root.named_child_count
            size += root.end_byte
            _limit(files<=4096 and entries<=65536 and size<=64*1024*1024)
            _need(not root.has_error and b"\\u" not in ev._data[file],
                  "incomplete or escaped Java declarations")
            package = ""
            for i,n in enumerate(children(root)):
                if n.type=="package_declaration":
                    _need(i==0,"ambiguous package")
                    package = _qualified(n)+"."
                elif n.type in _DECLARATIONS:
                    d = Decl(file,package,_simple(n.child_by_field_name("name")),n)
                    self.by_name.setdefault(d.qualified,[]).append(d)
                    self.by_node[file,n] = d.qualified
                else:
                    _need(n.type in ("import_declaration","module_declaration"),
                          "expected top-level Java declarations")

    def one(self,name):
        candidates = self.by_name.get(name,())
        _need(candidates,"missing Java type declaration")
        _need(len(candidates)==1,"ambiguous Java type declaration")
        d = candidates[0]
        _need(d.node.type=="class_declaration","expected an ordinary class")
        return d

    def unit(self,d):
        if d.file not in self.imports:
            imports = {}
            root = d.node.parent
            _limit(root.named_child_count<=1024)
            for n in children(root):
                if n.type!="import_declaration":
                    continue
                _need(not any(s.type in {"static","asterisk"} for s in n.children),
                      "wildcard or static imports are outside the type model")
                path = _qualified(n)
                simple = path.rsplit(".",1)[-1]
                _need("." in path and imports.setdefault(simple,path)==path,"ambiguous Java imports")
                _need(not any(x.file==d.file and x.qualified!=path
                              for x in self.by_name.get(d.package+simple,())),
                      "conflicting import and local declaration")
            self.imports[d.file] = imports
        return self.imports[d.file]

    def lookup(self,d,name):
        imports = self.unit(d)
        if "." in name:
            first = name.split(".",1)[0]
            _need(first not in imports and d.package+first not in self.by_name,
                  "qualified type could refer to a nested member")
            return name,"qualified"
        if name in imports:
            return imports[name],"import"
        return d.package+name,"package"

    def parent(self,d):
        if d.qualified in self.parents:
            return self.parents[d.qualified]
        n = d.node
        _limit(n.child_count<=32)
        _need(not any(c.type in ("type_parameters","permits","super_interfaces") for c in children(n)),
              "generic, sealed or interface-bearing class")
        self.unit(d)
        clause = n.child_by_field_name("superclass")
        result = None,None
        if clause:
            _limit(clause.descendant_count<=96 and clause.end_byte-clause.start_byte<=1024)
            names = children(clause)
            _need(len(names)==1 and names[0].type in {"type_identifier","scoped_type_identifier"},
                  "unsupported superclass spelling")
            token = names[0].text
            _need(token.isascii() and _NAME.fullmatch(token.decode()),"unsupported superclass spelling")
            name,how = self.lookup(d,token.decode())
            parent = self.one(name)
            flags = _modifiers(parent.node)
            _need("final" not in flags and "sealed" not in flags and "non-sealed" not in flags,
                  "closed or restricted parent class")
            _need(d.package==parent.package or "public" in flags,"parent class is not accessible")
            result = parent,how
        self.parents[d.qualified] = result
        return result

    def lineage(self,d):
        nodes,seen = [],set()
        while d:
            _limit(len(nodes)<=_DEPTH)
            _need(d.qualified not in seen,"cyclic Java inheritance")
            seen.add(d.qualified)
            parent,how = self.parent(d)
            nodes.append((d,how))
            d = parent
        return nodes


def headers(view):
    cached = getattr(view,"_java_type_headers",None)
    if cached is None:
        try:
            cached = Headers(view.evaluator)
        except (Unsupported,Exhausted) as exc:
            cached = type(exc),str(exc)
        view._java_type_headers = cached
    if type(cached) is tuple:
        raise cached[0](cached[1])
    return cached


def _fields(file,node):
    body = node.child_by_field_name("body")
    _limit(body.named_child_count<=512)
    fields = []
    for member in children(body):
        if member.type!="field_declaration":
            continue
        _limit(member.child_count<=520)
        flags = _modifiers(member)
        access = flags & {"private","protected","public"}
        _need(len(access)<=1,"conflicting Java field visibility")
        for var in member.children_by_field_name("declarator"):
            _limit(len(fields)<256)
            fields.append(dict(site=_at(file,var),access=next(iter(access),"package"),static="static" in flags))
    return fields


def _chain(nodes):
    return [dict(site=_at(d.file,d.node),identity=_tag(d.qualified),via=how) for d,how in nodes]


def describe(view,file,node,lang,*,contract):
    try:
        _need(lang=="java" and node.type=="class_declaration" and node.parent==view.evaluator.root_of(file),
              "expected a complete top-level Java class")
        index = headers(view)
        d = index.one(index.by_node[file,node])
        target = contract["base"]
        base = index.one(target if "." in target else index.lookup(d,target)[0])
        nodes = index.lineage(d)
        chain = _chain(nodes)
        base_tag = _tag(base.qualified)
        derived = any(row["identity"]==base_tag for row in chain[1:])
        model = contract["model"]
        facts = dict(kind="class-hierarchy",scope="java-ancestors",model=model,site=_at(file,node),
                     complete=True,status="solved",reasons=[],assumptions=list(_COMMON),chain=chain,
                     baseTag=base_tag,baseSite=_at(base.file,base.node),
                     depth=len(chain)-1,derived=derived)
        match = not derived
        if model!="ancestry":
            _need(derived,"selected class is outside the required hierarchy")
        if model=="parentCall":
            from .java_parent_call import NOTE, observe
            facts["hook"] = observe(view,nodes,base,contract)
            facts["assumptions"].append(NOTE)
            match = bool(facts["hook"]["missing"])
        if model=="privateFields":
            fields = _fields(file,node)
            exposed = [i for i,row in enumerate(fields) if row["access"]!="private"]
            facts.update(fields=fields,exposed=exposed)
            facts["assumptions"].append(_FIELDS)
            match = bool(exposed)
        facts["comparison"] = "present" if match else "absent"
        facts["evidenceTag"] = _tag(facts)
        return facts
    except (Unsupported,Exhausted) as exc:
        return dict(unknown(str(exc)),status=exc.reason.value)


def _valid(f,path):
    from .review_inputs import _member, _site
    from .review_queue import _clear
    chain,base,depth = f.get("chain"),f.get("baseSite"),f.get("depth")
    if (f.get("scope")!="java-ancestors" or not _site(base) or type(depth) is not int
            or not 1<=depth<=_DEPTH or type(chain) is not list or len(chain)!=depth+1
            or f.get("derived") is not True or f["site"]["file"]!=path):
        return False
    seen,sites = set(),set()
    for i,row in enumerate(chain):
        if (not _clear(row) or not _site(row.get("site")) or type(row.get("identity")) is not str
                or len(row["identity"])!=64 or row["identity"] in seen
                or i==0 and row["site"]!=f["site"] or "via" not in row
                or row["via"] not in ((None,) if i==depth else ("qualified","import","package"))
                or (row["identity"]==f.get("baseTag"))!=(row["site"]==base)):
            return False
        marker = row["site"]["file"],row["site"]["byteOffset"]["start"]
        if marker in sites:
            return False
        sites.add(marker)
        seen.add(row["identity"])
    if type(f.get("baseTag")) is not str or f["baseTag"] not in seen or base==f["site"]:
        return False
    if f["model"]=="parentCall":
        from .java_parent_call import NOTE, verify
        return f["assumptions"]==_COMMON+[NOTE] and verify(f)
    if f["model"]=="ancestry":
        return f["assumptions"]==_COMMON and "fields" not in f and "exposed" not in f
    rows = f.get("fields")
    if f["assumptions"]!=_COMMON+[_FIELDS] or type(rows) is not list or len(rows)>256 or f.get("exposed")!=[]:
        return False
    end = -1
    for row in rows:
        if (not _clear(row) or row.get("access")!="private" or type(row.get("static")) is not bool
                or not _member(f["site"],row.get("site")) or row["site"]["byteOffset"]["start"]<=end):
            return False
        end = row["site"]["byteOffset"]["end"]
    return True


def check(f,side,path):
    from .review_inputs import _site
    from .review_observations import _point
    try:
        if (side["language"]=="java" and f.get("comparison")=="absent" and _point(side,path)
                and side.get("matchByteOffset")==side["byteOffset"] and _site(f.get("site"))
                and f["site"]["line"]==side["line"] and f["site"]["byteOffset"]==side["byteOffset"]
                and _valid(f,path) and f.get("evidenceTag")==_tag({k:v for k,v in f.items() if k!="evidenceTag"})):
            if f["model"]=="parentCall":
                return None,(f["model"],f["baseTag"],f["hook"]["methodTag"],f["hook"]["arity"])
            return None,(f["model"],f["baseTag"])
    except (TypeError,ValueError,RecursionError):
        pass
    return "unverified",None
