"""Compile and replay a bounded structural subset of JSON Schema 2020-12.

Object names in the lowered schema and value use the same local numbering.
Scalar contents never enter the replay tree. Unsupported assertions abstain.
"""
from __future__ import annotations

from hashlib import sha256
import json

from .decision_errors import Exhausted, Unsupported

NODES, DEPTH, WIDTH, STEPS = 512, 24, 128, 32768
TYPES = ("array","object","integer","number","string","boolean","null")
COUNTS = ("minItems","maxItems","minProperties","maxProperties","minLength","maxLength",
          "minContains","maxContains")
SINGLE = ("items","contains","additionalProperties","propertyNames","if","then","else","not",
          "unevaluatedProperties","unevaluatedItems")
GROUPS = ("prefixItems","anyOf","oneOf","allOf")
DIALECT = "https://json-schema.org/draft/2020-12/schema"


def need(ok, reason="unsupported value schema"):
    if not ok:
        raise Unsupported(reason)


def limit(ok):
    if not ok:
        raise Exhausted("value schema budget exceeded")


def digest(data):
    return sha256(json.dumps(data,ensure_ascii=True,separators=(",",":"),sort_keys=True).encode()).hexdigest()


def checked_copy(obj, *, encoded=False):
    """Limit even a cyclic or heavily shared programmatic request before encoding."""
    from .contracts import _require
    remaining = NODES*2
    size = 65536

    def copy(x,depth):
        nonlocal remaining,size
        remaining -= 1
        _require(remaining>=0 and depth<=DEPTH*2, "excessive schema")
        if type(x) in (list,dict):
            _require(len(x)<=WIDTH,"schema too wide")
            if type(x) is list:
                return [copy(v,depth+1) for v in x]
            _require(all(type(k) is str for k in x),"expected string schema keys")
            return {copy(k,depth+1):copy(v,depth+1) for k,v in x.items()}
        if type(x) is str:
            _require(len(x)<=size and not any(0xd800<=ord(c)<=0xdfff for c in x),"invalid schema text")
            size -= len(x)
        else:
            _require(x is None or type(x) is bool or type(x) is int and abs(x)<2**53,
                     "expected a JSON value with finite safe integers")
        return x

    result = copy(obj,0)
    data = json.dumps(result,ensure_ascii=False,separators=(",",":")).encode()
    _require(len(data)<=65536,"excessive schema")
    return (result,data) if encoded else result


def compile_schema(schema, *, replay=False):
    """Reject unknown semantics even in an apparently unreachable alternative."""
    from .shape_domain import Domain
    domain = Domain(replay)
    fields = {}
    pending = []
    document = type(schema) is dict and "$schema" in schema
    extended = False
    left = NODES

    def field(key):
        need(type(key) is str)
        if replay:
            need(key.startswith("k") and 2<=len(key)<=5 and key[1:].isascii() and key[1:].isdigit()
                 and key=="k"+str(int(key[1:])) and int(key[1:])<NODES)
            fields[key] = key
        elif key not in fields:
            limit(len(fields)<NODES)
            fields[key] = "k"+str(len(fields))
        return fields[key]

    def names(v):
        need(type(v) is list)
        out = [field(k) for k in v]
        need(len(out)==len(set(out)))
        return out

    def lower(rule,depth):
        nonlocal left,extended
        left -= 1
        limit(left>=0 and depth<=DEPTH)
        if type(rule) is bool:
            return rule
        need(type(rule) is dict)
        out = {}
        for key,v in sorted(rule.items()):
            if key=="$schema":
                need(document and (depth==0 or "$id" in rule)
                     and (v is True if replay else v==DIALECT))
            elif key in ("$id","$anchor","$dynamicAnchor","$dynamicRef") or document and key=="$ref":
                need(document)
                extended = True
            elif key=="$comment":
                need(not replay and type(v) is str)
            elif key=="$defs":
                from .schema_links import definitions
                out[key] = {k:lower(t,depth+1) for k,t in definitions(v,replay)}
            elif key=="$ref":
                pending.append((out,v))
            elif key=="type":
                ts = v if type(v) is list else [v]
                need(ts and all(type(t) is str and t in TYPES for t in ts) and len(ts)==len(set(ts)))
                out[key] = ts
            elif key in COUNTS:
                need(type(v) is int and 0<=v<2**53)
                out[key] = v
            elif key=="required":
                out[key] = names(v)
            elif key=="dependentRequired":
                need(type(v) is dict)
                out[key] = {field(k):names(t) for k,t in sorted(v.items())}
            elif key=="patternProperties":
                need(type(v) is dict)
                out[key] = {domain.pattern(k):lower(t,depth+1) for k,t in sorted(v.items())}
            elif key in ("properties","dependentSchemas"):
                need(type(v) is dict)
                out[key] = {field(k):lower(t,depth+1) for k,t in sorted(v.items())}
            elif key in SINGLE:
                out[key] = lower(v,depth+1)
            elif key in GROUPS:
                need(type(v) is list and v)
                out[key] = [lower(t,depth+1) for t in v]
            else:
                out[key] = domain.keyword(key,v)
        return out

    result = lower(schema,0)
    if extended:
        from .schema_documents import Document
        result["$schema"] = True
        domain.document = Document(schema,result,fields,domain,replay)
        domain.links = domain.document.links
    elif pending:
        from .schema_links import connect
        domain.links = connect(pending,schema,result,fields,replay)
    return result,fields,domain


def validate_shape(shape, lengths, domain):
    """Check the complete projected evidence, including unconstrained members."""
    remaining = NODES
    need(type(lengths) is list and len(lengths)<=NODES and
         all(type(n) is int and 0<=n<=65536 for n in lengths))

    def visit(x,depth):
        nonlocal remaining
        remaining -= 1
        limit(depth<=DEPTH and remaining>=0)
        need(type(x) is list and 1<=len(x)<=3 and type(x[0]) is str and x[0] in TYPES)
        kind = x[0]
        if domain.active and kind not in ("array","object"):
            domain.validate_atom(x,lengths)
        elif kind=="string":
            need(len(x)==2 and type(x[1]) is int and 0<=x[1]<=65536)
        elif kind=="array":
            need(len(x)==2 and type(x[1]) is list and len(x[1])<=WIDTH)
            for item in x[1]:
                visit(item,depth+1)
        elif kind=="object":
            need(len(x)==2 and type(x[1]) is list and len(x[1])<=WIDTH)
            seen = set()
            extra = 0
            for row in x[1]:
                need(type(row) is list and len(row)==3)
                k,n,child = row
                need(type(n) is int and 0<=n<=65536 and type(k) is str and 2<=len(k)<=5 and k not in seen)
                if not domain.active and k=="u"+str(extra):
                    extra += 1
                else:
                    need(k[0]=="k" and k[1:].isascii() and k[1:].isdigit())
                    index = int(k[1:])
                    need(index<len(lengths) and k=="k"+str(index) and lengths[index]==n)
                seen.add(k)
                visit(child,depth+1)
        else:
            need(len(x)==1)
    visit(shape,0)
    return NODES-remaining


def solve(rule,shape,lengths,domain,data):
    from .shape_domain import identity
    constant_nodes = 0
    constants = domain.bind(data,lengths)
    for item in constants:
        constant_nodes += validate_shape(item,lengths,domain)
        limit(constant_nodes<=NODES)
    domain.keys = [identity(item) for item in constants]
    count = validate_shape(shape,lengths,domain)
    remaining = STEPS
    stack = []

    def spend(n=1):
        nonlocal remaining
        remaining -= n
        limit(remaining>=0)

    def check(s,x,into=None):
        spend()
        if type(s) is bool:
            return None if s else "false"
        kind = x[0]
        if "type" in s and kind not in s["type"] and not (kind=="integer" and "number" in s["type"]):
            return "type"
        if domain.active:
            spend(len(s.get("enum",())))
            if issue:=domain.failure(s,x):
                return issue
        if kind in ("array","object","string"):
            size = x[1] if kind=="string" else len(x[1])
            suffix = {"array":"Items","object":"Properties","string":"Length"}[kind]
            if size<s.get("min"+suffix,0):
                return "min"+suffix
            if size>s.get("max"+suffix,size):
                return "max"+suffix
        # Annotation sets are local to one instance, and needed only under an
        # unevaluated constraint. Publish marks to a parent only on success.
        tail = ("unevaluatedItems" if kind=="array" else
                "unevaluatedProperties" if kind=="object" else None)
        marks = set() if into is not None or tail is not None and tail in s else None
        if "$ref" in s and check(domain.links[s["$ref"]],x,marks):
            return "$ref"
        if "$dynamicRef" in s and check(domain.document.resolve(s["$dynamicRef"],stack),x,marks):
            return "$dynamicRef"
        if kind=="array":
            prefix = s.get("prefixItems",())
            for sub,value in zip(prefix,x[1]):
                if failed:=check(sub,value):
                    return failed
            if "items" in s:
                for value in x[1][len(prefix):]:
                    if failed:=check(s["items"],value):
                        return failed
            if marks is not None:
                end = len(x[1]) if "items" in s else min(len(prefix),len(x[1]))
                marks.update(range(end))
            if "contains" in s:
                hits = 0
                for i,v in enumerate(x[1]):
                    if check(s["contains"],v) is None:
                        hits += 1
                        if marks is not None:
                            marks.add(i)
                if hits<s.get("minContains",1) or hits>s.get("maxContains",hits):
                    return "contains"
        if kind=="object":
            spend(len(x[1])+len(s.get("required",())))
            members = {k for k,_,_ in x[1]}
            if not members.issuperset(s.get("required",())):
                return "required"
            props = s.get("properties",{})
            patterns = s.get("patternProperties")
            for k,n,v in x[1]:
                if "propertyNames" in s:
                    key = ["string",n,int(k[1:])] if domain.active else ["string",n]
                    if check(s["propertyNames"],key):
                        return "propertyNames"
                if k in props:
                    if failed:=check(props[k],v):
                        return failed
                covered = k in props
                if patterns:
                    spend(len(patterns))
                    number = int(k[1:])
                    for label,child in patterns.items():
                        if domain.patterns.matches(number,label):
                            covered = True
                            if check(child,v):
                                return "patternProperties"
                if not covered and "additionalProperties" in s and check(s["additionalProperties"],v):
                    return "additionalProperties"
                if marks is not None and (covered or "additionalProperties" in s):
                    marks.add(k)
                required = s.get("dependentRequired",{}).get(k,())
                spend(len(required))
                if not members.issuperset(required):
                    return "dependentRequired"
                if k in s.get("dependentSchemas",{}) and check(s["dependentSchemas"][k],x,marks):
                    return "dependentSchemas"
        for sub in s.get("allOf",()):
            if check(sub,x,marks):
                return "allOf"
        if "anyOf" in s:
            match = False
            for sub in s["anyOf"]:
                if check(sub,x,marks) is None:
                    match = True
                    if marks is None:
                        break
            if not match:
                return "anyOf"
        if "oneOf" in s and sum(check(sub,x,marks) is None for sub in s["oneOf"])!=1:
            return "oneOf"
        if "not" in s and check(s["not"],x) is None:
            return "not"
        if "if" in s:
            branch = "then" if check(s["if"],x,marks) is None else "else"
            if branch in s and check(s[branch],x,marks):
                return branch
        if marks is not None:
            if tail in s:
                spend(len(x[1]))
                for i,value in enumerate(x[1]):
                    key,child = (i,value) if kind=="array" else (value[0],value[2])
                    if key not in marks:
                        if check(s[tail],child):
                            return tail
                        marks.add(key)
            if into is not None:
                spend(len(marks))
                into.update(marks)
        return None

    if domain.document and domain.document.late:
        check = domain.document.scoped(check,stack)
    issue = check(rule,shape)
    return dict(valid=issue is None,comparison="present" if issue else "absent",
                issue=issue,nodes=count,steps=STEPS-remaining)


def plan(schema,cache,*,replay=False):
    """One template per batch. No instance projection or budget is cached."""
    if replay:
        # The report is untrusted even if its schemaTag matches a previous row.
        schema,key = checked_copy(schema,encoded=True)
        tag = None
    else:
        # Binding already made an isolated, typed and size-checked copy.
        tag = key = digest(schema)
    if cache is None:
        return (*compile_schema(schema,replay=replay),tag)
    saved = cache.get(key)
    if saved is None:
        saved = compile_schema(schema,replay=replay)
        cache.clear()
        cache[key] = saved
    rule,fields,prototype = saved
    # Pattern tables and the domain hold instance-local masks, literals
    # and numeric ranks during evaluation. Only the read-only graph is shared.
    from copy import copy
    domain = copy(prototype)
    if prototype.patterns is not None:
        domain.patterns = copy(prototype.patterns)
    return rule,fields.copy(),domain,tag
