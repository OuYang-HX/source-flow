"""Query a declaration property without assuming that the target has a body."""
from .argument_sources import _at
from .call_contexts import _IDENTIFIER, _need
from .current_instance import _OBJECT
from .decision_errors import Exhausted
from .direct_calls import arguments, parameters
from .model import children
from .predicates import parts

NOTE = ("unique same-class Java declaration with positional arguments, well-typed source, "
        "explicit method modifiers only, no inference about a native implementation")
ACCESS = {"private","protected","public"}
FLAGS = ACCESS | {"final","static","synchronized","native"}
_SHAPE = "expected one same-class method with ordinary modifiers"


def bind(obj):
    from .contracts import _require,_shape
    keys = ["model","entry","modifier"]
    if "receiver" in obj:
        _require(type(obj["receiver"]) is str and obj["receiver"]=="exact","expected an exact receiver")
        keys.append("receiver")
    _shape(obj,*keys)
    _require(type(obj["entry"]) is str and _IDENTIFIER.fullmatch(obj["entry"])
             and type(obj["modifier"]) is str and obj["modifier"] in FLAGS,"expected a Java method modifier")
    return dict(obj)


def _valid(flags,instance,body):
    return (type(flags) is list and len(flags)<=len(FLAGS)
            and all(type(x) is str and x in FLAGS for x in flags)
            and flags==sorted(set(flags)) and len(ACCESS.intersection(flags))<=1
            and ("static" in flags)!=instance and body is ("native" not in flags))


def resolve(callers,file,node,entry,contract):
    instance = "receiver" in contract
    actuals = arguments(node,"java")
    receiver = node.child_by_field_name("object")
    name = node.child_by_field_name("name")
    _need((not receiver or instance and receiver.type=="this") and name and name.type=="identifier"
          and name.end_byte-name.start_byte<=128,_SHAPE)
    key = name.text.decode()
    _need(_IDENTIFIER.fullmatch(key) and key not in _OBJECT,_SHAPE)
    index = callers.resolver._index("java")
    owner = index.owner(file,node)
    _need(not isinstance(owner,str) and owner.node.type=="class_declaration"
          and entry[1].parent.parent==owner.node,_SHAPE)
    group = index.method_group(owner,None,key)
    _need(not isinstance(group,str) and group[0]==owner and len(group[1])==1,_SHAPE)
    target, = group[1]
    if target.descendant_count>4096 or target.end_byte-target.start_byte>262144:
        raise Exhausted("method declaration limit exceeded")
    _need(target.type=="method_declaration" and b"\\u" not in target.text,_SHAPE)
    formals = parameters(target,"java",declaration=True)
    _need(len(actuals)==len(formals),_SHAPE)
    flags = sorted(t.type for m in children(target) if m.type=="modifiers" for t in parts(m))
    body = target.child_by_field_name("body") is not None
    _need(_valid(flags,instance,body),_SHAPE)
    modifier = contract["modifier"]
    return dict(declaration=_at(file,target),declaringType=_at(file,owner.node),modifier=modifier,
                modifiers=flags,modifierMatch=modifier in flags,hasBody=body,arity=len(actuals))


def verify(f):
    from .review_inputs import _member,_site
    from .shape_schema import digest
    flags = f.get("modifiers")
    owner = f.get("declaringType")
    modifier = f.get("modifier")
    instance = "receiver" in f
    if (not _valid(flags,instance,f.get("hasBody")) or not _site(owner)
            or type(modifier) is not str or modifier not in FLAGS or type(f.get("arity")) is not int
            or not 0<=f["arity"]<=64 or f["call"]!=f["site"]
            or instance and owner!=f["receiverSite"]
            or any(not _member(owner,f.get(k)) for k in ("declaration","call","entry"))
            or f.get("modifierMatch") is not (modifier in flags) or f["linked"] and modifier in flags):
        return "unverified",None
    try:
        if f.get("evidenceTag")!=digest({k:v for k,v in f.items() if k!="evidenceTag"}):
            return "unverified",None
    except (TypeError,ValueError,RecursionError):
        return "unverified",None
    return None,("entry-declaration",f["entryKey"],f["entry"]["file"],modifier,f.get("receiver"))
