"""Source spelling of an external Java operation and its direct entry context."""
from hashlib import sha256

from .argument_sources import _at
from .call_contexts import _IDENTIFIER, _Paths, _need, remember
from .callers import CallerIndexExhausted, CallerIndexUnavailable
from .decision_errors import Exhausted, Unsupported
from .direct_calls import IndexLimit, Unresolved, _scope
from .entry_routes import explore, replay
from .model import children
from .structure import SyntaxIndexExhausted

NOTE = ("complete source type and import namespace, ordinary accessible external classes and methods, "
        "no generated bindings, reflection or alias calls")
ROUTE = ("syntactic direct calls from the named Java entry, no path feasibility, deployment or container inference")
_SHAPE = "expected one external type construction or type-qualified Java call"
_NAMES = "expected a single unshadowed external type name"


def _type(s):
    return (type(s) is str and 3<=len(s)<=512 and 1<=s.count(".")<=7
            and all(_IDENTIFIER.fullmatch(part) for part in s.split(".")))


def bind(obj):
    from .contracts import _file,_require,_shape
    keys = ["model","entry","ownerType","operation"]
    if "entryFile" in obj:
        _file(obj["entryFile"])
        keys.append("entryFile")
    if "receiver" in obj:
        _require(type(obj["receiver"]) is str and obj["receiver"]=="exact","expected an exact receiver")
        keys.append("receiver")
    _shape(obj,*keys)
    _require(_type(obj["ownerType"]) and all(type(obj[k]) is str and _IDENTIFIER.fullmatch(obj[k])
                                               for k in ("entry","operation")),"expected entry, type and operation names")
    return dict(obj)


def _name(node):
    _need(node and node.end_byte-node.start_byte<=512,_NAMES)
    return node.text.decode()


def _operation(node):
    if node.type=="expression_statement":
        nodes = children(node)
        _need(len(nodes)==1,_SHAPE)
        node = nodes[0]
    args = node.child_by_field_name("arguments")
    _need(args and args.type=="argument_list" and args.child_count<=192,_SHAPE)
    if node.type=="object_creation_expression":
        name = node.child_by_field_name("type")
        _need(name and name.type in ("type_identifier","scoped_type_identifier") and children(node)==[name,args],
              _SHAPE)
        return node,name,"new"
    obj,member = node.child_by_field_name("object"),node.child_by_field_name("name")
    _need(node.type=="method_invocation" and obj and obj.type in ("identifier","field_access")
          and member and member.type=="identifier" and children(node)==[obj,member,args],_SHAPE)
    operation = _name(member)
    _need(_IDENTIFIER.fullmatch(operation),_SHAPE)
    return node,obj,operation


def _key(name):
    return sha256(name.encode()).hexdigest()


def _resolve(callers,file,node,expected):
    call,name,operation = _operation(node)
    spelling = _name(name)
    _need(_type(spelling) or _IDENTIFIER.fullmatch(spelling),_NAMES)
    index = callers.resolver._index("java")
    owner = index.owner(file,call)
    _need(not isinstance(owner,str) and owner.node.type=="class_declaration",_NAMES)
    resolved = index.external_type(owner,spelling,expected)
    _need(resolved and _type(resolved[0]),_NAMES)
    return call,resolved[0],resolved[1],operation


def describe(callers,file,node,lang,*,contract,_plans=None):
    local = contract["model"]=="entry-declaration"
    if local:
        from . import entry_declaration
    f = dict(kind="call-contexts",model=contract["model"],complete=False,status="unsupported",comparison="unknown",
             assumptions=[entry_declaration.NOTE if local else NOTE,ROUTE],reasons=[])
    try:
        _need(lang=="java",_SHAPE)
        paths = _Paths(callers,file,lang)
        entry = paths.entry(contract,"entry")
        root,_ = paths.source(file)
        owner = _scope(node,root,lang)
        _need(owner.type=="method_declaration",_SHAPE)
        if owner.descendant_count>4096 or owner.end_byte-owner.start_byte>262144:
            raise Exhausted("entry use method limit exceeded")
        _need(b"\\u" not in owner.text,_NAMES)
        if paths.current:
            paths.current.observe(file,node)
        paths.function((file,owner))
        if local:
            call = node
            extra = entry_declaration.resolve(callers,file,node,entry,contract)
            matches = extra["modifierMatch"]
        else:
            call,name,via,op = _resolve(callers,file,node,contract["ownerType"])
            owner_ok,operation_ok = name==contract["ownerType"],op==contract["operation"]
            matches = owner_ok and operation_ok
            extra = dict(binding=via,expected=[_key(contract["ownerType"]),_key(contract["operation"])],
                         observed=[_key(name),_key(op)],ownerMatch=owner_ok,operationMatch=operation_ok)
        # Type spelling, operation and lexical scope were checked for
        # this exact site. Only the predecessor subgraph can be shared.
        origin = file,owner
        key = "entry-use",origin,entry,contract.get("receiver")
        route = _plans.get(key) if _plans is not None else None
        if route is None:
            route = explore(paths,origin,entry)
            if _plans is not None:
                remember(_plans,key,route)
        frames,hops = route
    except (Exhausted,CallerIndexExhausted,IndexLimit,SyntaxIndexExhausted,RecursionError) as exc:
        return dict(f,status="exhausted",reasons=[str(exc) or "entry use limit exceeded"])
    except (Unsupported,Unresolved,CallerIndexUnavailable) as exc:
        return dict(f,reasons=[str(exc) or _SHAPE])
    if paths.current:
        paths.current.evidence(f,f["assumptions"])
    f.update(**extra,complete=True,status="solved",site=_at(file,node),call=_at(file,call),
             entry=_at(*entry),entryKey=_key(contract["entry"]),linked=hops is not None,hops=hops,frames=frames,
             comparison="present" if matches and hops is not None else "absent")
    if local:
        from .shape_schema import digest
        f["evidenceTag"] = digest(f)
    return f


def _digest(s):
    return type(s) is str and len(s)==64 and all(c in "0123456789abcdef" for c in s)


def verify(f,side,path):
    from .current_instance import NOTE as EXACT
    from .review_inputs import _site
    fail = "unverified",None
    site,call = f.get("site"),f.get("call")
    notes = f["assumptions"]
    local = f.get("model")=="entry-declaration"
    if local:
        from . import entry_declaration
    if (side.get("language")!="java" or (entry_declaration.NOTE if local else NOTE) not in notes or ROUTE not in notes
            or not _site(site) or site["file"]!=path or site["byteOffset"]!=side.get("byteOffset")
            or site["line"]!=side.get("line") or not _site(call) or call["file"]!=path
            or call["byteOffset"]["start"]!=site["byteOffset"]["start"]
            or call["byteOffset"]["end"]>site["byteOffset"]["end"] or call["line"]!=site["line"]
            or not _digest(f.get("entryKey"))):
        return fail
    scope = f.get("receiverSite")
    if "receiver" in f:
        if f["receiver"]!="exact" or EXACT not in notes or not _site(scope) or scope["file"]!=path:
            return fail
    elif "receiverSite" in f or EXACT in notes:
        return fail
    if ("hops" not in f or not replay(f.get("frames"),site,f.get("entry"),f["hops"],scope)
            or f.get("linked") is not (f["hops"] is not None)):
        return fail
    if local:
        return entry_declaration.verify(f)
    if (f.get("binding") not in ("qualified","import","java.lang")
            or any(type(f.get(k)) is not list or len(f[k])!=2 or not all(map(_digest,f[k]))
                   for k in ("expected","observed"))):
        return fail
    same = [x==y for x,y in zip(f["expected"],f["observed"],strict=True)]
    if (f.get("ownerMatch") is not same[0] or f.get("operationMatch") is not same[1]
            or all(same) and f["linked"]):
        return fail
    return None,("entry-use",f["entryKey"],f["entry"]["file"],f["expected"],f.get("receiver"))


def brief(f):
    if f["model"]=="entry-declaration":
        return dict(linked=f["linked"],hops=f["hops"],modifier=f["modifier"],modifierMatch=f["modifierMatch"],
                    declarationLine=f["declaration"]["line"],entryLine=f["entry"]["line"],visited=len(f["frames"]))
    return dict(linked=f["linked"],hops=f["hops"],ownerMatch=f["ownerMatch"],
                operationMatch=f["operationMatch"],binding=f["binding"],
                entryLine=f["entry"]["line"],visited=len(f["frames"]))
