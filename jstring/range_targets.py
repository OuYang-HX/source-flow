"""Identify a qualified observation without resolving or invoking its target."""
import re

from .direct_calls import arguments
from .name_checks import _ECMA
from .range_program import need
from .shape_schema import digest
from .structure import position

NOTE = "the named external receiver and member are available, lookup has no effects, no dispatch inferred"
_NAME = re.compile(rb"[A-Za-z_][A-Za-z_0-9]{0,127}")
_DOT = {"python":"attribute","go":"selector_expression","rust":"field_expression",
        "c":"field_expression","cpp":"field_expression",**dict.fromkeys(_ECMA,"member_expression")}
_SCOPE = {"cpp":"qualified_identifier","rust":"scoped_identifier"}


def validate(policy):
    from .contracts import _require
    if "receiver" in policy:
        _require(policy["receiver"]=="qualified","expected receiver qualified")


def selected(node,lang,policy):
    from .handle_syntax import call
    if "receiver" in policy:
        return qualified(node,lang)[1]
    return call(node,lang)[1]


def qualified(node,lang,owner=None):
    args = arguments(node,lang)
    group = node.child_by_field_name("arguments")
    if lang=="java":
        need(node.child_count==4 and node.child(3)==group,"expected a simple qualified method")
        base,op,member = node.children[:3]
    else:
        head = node.child_by_field_name("function")
        need(head and node.children==[head,group] and head.child_count==3
             and head.type in (_DOT.get(lang),_SCOPE.get(lang)),"expected a simple qualified method")
        base,op,member = head.children
        need(op.type==("::" if head.type==_SCOPE.get(lang) else "."),"unsupported member access")
    need(op.type in (".","::") and base.type in ("identifier","namespace_identifier")
         and member.type in ("identifier","property_identifier","field_identifier")
         and _NAME.fullmatch(base.text) and _NAME.fullmatch(member.text),"expected plain receiver and member names")
    if owner is not None:
        # Later local declarations can shadow an earlier read in Python and JS.
        # Do not try to infer an external binding in a procedure reusing its name.
        pending = [owner]
        while pending:
            part = pending.pop()
            if part.type=="identifier" and part!=base and part!=member and part.text==base.text:
                need(False,"ambiguous external receiver")
            pending.extend(part.named_children)
    key = digest([base.text.decode("ascii"),op.type,member.text.decode("ascii")])
    info = dict(base=position(base),member=position(member),operator=op.type,identity=key)
    return base.text,args,info


def verify(record,site,path,policy,lang):
    from .review_observations import _point
    need(("receiverSite" in record)==("receiver" in policy))
    if "receiver" not in policy:
        return None
    descriptor = record["receiverSite"]
    base,member,op,key = (descriptor[k] for k in ("base","member","operator","identity"))
    need(type(descriptor) is dict and len(descriptor)==4 and _point(base,path) and _point(member,path)
         and (op=="." or (op=="::" and lang in _SCOPE))
         and type(key) is str and re.fullmatch("[a-f0-9]{64}",key))
    a,b,s = base["byteOffset"],member["byteOffset"],site["byteOffset"]
    need(s["start"]==a["start"] and a["end"]+len(op)<=b["start"] and b["end"]<s["end"]
         and base["line"]==site["line"]<=member["line"])
    return descriptor


def model(policy,record):
    if "receiver" not in policy:
        return policy
    return policy,record["receiverSite"]["identity"],record.get("argumentIndex")
