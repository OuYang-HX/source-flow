"""Check an explicit structural contract at one whole call."""
import re

from . import shape_schema as spec, shape_source
from .arguments import _at
from .decision_errors import Exhausted, Unsupported

_ASSUMPTIONS = ("JSON data model with ordinary own fields and arrays, Unicode scalar lengths",
                "plain local bindings with no hidden writes, proxies, conversions or custom iteration",
                "valid source in the selected grammar, conditional on reaching the selected call")


def bind(obj):
    from .contracts import _int, _require, _shape
    flow = None
    if "flow" in obj:
        from . import shape_flow
        obj = obj.copy()
        flow = shape_flow.bind(obj.pop("flow"))
    extra = {}
    if "layout" in obj:
        from .shape_layout import options
        extra = options(obj)
    else:
        _shape(obj,"index","schema")
    if flow is not None:
        _require(extra.get("layout") in (None,"go-composite","java-collections"),"unsupported flow layout")
        extra["flow"] = flow
    _int(obj["index"],0,7)
    _require(type(obj["schema"]) in (dict,bool),"expected an object or boolean schema")
    return dict(index=obj["index"],schema=spec.checked_copy(obj["schema"]),**extra)


def unknown(reason):
    return dict(kind="value-schema",status="unsupported",complete=False,comparison="unknown",
                assumptions=[],reasons=[reason])


def _tag(tag,index,rule,lengths,shape,site,argument,data,layout):
    payload = [tag,index,rule,lengths,shape,site["byteOffset"],argument["byteOffset"]]
    if data is not None:
        payload.append(data)
    if layout:
        payload.append(layout)
    return spec.digest(payload)


def source_key(contract):
    """Schema-independent part of an already bound contract."""
    flow = contract.get("flow")
    return (contract["index"],contract.get("layout"),
            tuple(sorted(contract.get("constructors",{}).items())),
            None if flow is None else (flow["helpers"],tuple(flow["booleanInputs"])))


def describe(view,file,node,lang,*,contract,_plans=None):
    try:
        key = (file,node,source_key(contract)) if _plans is not None else None
        if "flow" in contract:
            from . import shape_flow
            return shape_flow.describe(view,file,node,lang,contract,list(_ASSUMPTIONS),_plans,key)
        schema = contract["schema"]
        rule,fields,domain = spec.compile_schema(schema)
        index = contract["index"]
        assumptions = list(_ASSUMPTIONS)
        cached = _plans.get(key) if _plans is not None else None
        if cached is not None:
            arg,value,layout = cached
        elif "layout" in contract:
            from . import shape_layout
            arg,value,layout = shape_layout.read(node,lang,index,contract)
        else:
            arg,value = shape_source.read(node,lang,index)
            layout = {}
        if layout:
            from .shape_layout import ASSUMPTIONS
            assumptions.append(ASSUMPTIONS[contract["layout"]])
        shape,data = domain.project(value,fields)
        if _plans is not None and cached is None:
            _plans.clear()
            _plans[key] = arg,value,layout
        lengths = [len(k) for k in fields]
        result = spec.solve(rule,shape,lengths,domain,data)
        tag = spec.digest(schema)
        site,argument = _at(file,node),_at(file,arg)
        if data is not None:
            result["domain"] = data
        if domain.annotations:
            result["annotations"] = sorted(domain.annotations)
        return dict(kind="value-schema",complete=True,status="solved",reasons=[],site=site,
                    argument=argument,index=index,assumptions=assumptions,schemaTag=tag,**layout,
                    schema=rule,lengths=lengths,shape=shape,
                    evidenceTag=_tag(tag,index,rule,lengths,shape,site,argument,data,layout),**result)
    except (RecursionError,Exhausted):
        return dict(unknown("value schema budget exceeded"),status="exhausted")
    except Unsupported as exc:
        return unknown(str(exc))


def check(f,side,path):
    from .review_inputs import _site, _member
    from .review_observations import _point
    if f.get("comparison")=="present":
        return "match",None
    if "flow" in f:
        from . import shape_flow
        return shape_flow.check(f,side,path,list(_ASSUMPTIONS))
    fail = "unverified",None
    index,tag = f.get("index"),f.get("schemaTag")
    site,argument = f.get("site"),f.get("argument")
    shape,lengths = f.get("shape"),f.get("lengths")
    assumptions = list(_ASSUMPTIONS)
    layout = {}
    if "layout" in f:
        from . import shape_layout
        try:
            layout = shape_layout.evidence(f,side["language"])
        except Unsupported:
            return fail
        assumptions.append(shape_layout.ASSUMPTIONS[layout["layout"]])
    elif side["language"] not in shape_source.LANGUAGES:
        return fail
    if (f.get("comparison")!="absent" or f.get("valid") is not True or "issue" not in f
            or f["assumptions"]!=assumptions
            or type(index) is not int or not 0<=index<=7 or type(tag) is not str
            or not re.fullmatch("[0-9a-f]{64}",tag) or type(f.get("evidenceTag")) is not str
            or not _point(side,path) or side.get("matchByteOffset")!=side["byteOffset"]
            or not _site(site) or site["file"]!=path or site["line"]!=side["line"]
            or site["byteOffset"]!=side["byteOffset"] or not _member(site,argument)
            or argument["byteOffset"]["end"]>=site["byteOffset"]["end"] or argument["line"]<site["line"]
            or type(f.get("steps")) is not int or type(f.get("nodes")) is not int):
        return fail
    try:
        data = f.get("domain")
        rule,fields,domain = spec.compile_schema(spec.checked_copy(f.get("schema")),replay=True)
        result = spec.solve(rule,shape,lengths,domain,data)
        keys = {"k"+str(i) for i in range(len(lengths))}
        if (f["schema"]!=rule or not set(fields)<=keys or not domain.active and set(fields)!=keys
                or f.get("annotations",[])!=sorted(domain.annotations)
                or _tag(tag,index,rule,lengths,shape,site,argument,data,layout)!=f["evidenceTag"]
                or any(f.get(k)!=v for k,v in result.items())):
            return fail
    except (RecursionError,ValueError):
        return fail
    return None,(index,tag,rule,layout.get("layoutTag"))
