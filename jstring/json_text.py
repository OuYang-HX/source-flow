"""Read bounded JSON text without evaluating the source or loading external data."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
import json

from .decision_errors import Exhausted, Unsupported

MODELS = ("json-syntax","json-duplicates","json-first-last","json-object","json-reserved")
CAP = 65536


def valid(spec):
    if type(spec) is not dict or spec.get("model") not in MODELS:
        return False
    required = {"model"}
    if "dialect" in spec or "nulls" in spec:
        if spec.get("dialect")!="postgresql" or spec.get("nulls")!="excluded":
            return False
        required.update(("dialect","nulls"))
    if spec["model"]=="json-reserved":
        for key in ("field","reserved"):
            v = spec.get(key)
            if type(v) is not str or not 1<=len(v)<=64 or not v.isascii() or not v.isprintable():
                return False
            required.add(key)
    return spec.keys()==required


class _Object(list):
    """Keep ordered pairs, including repeated names."""


class _Invalid(ValueError):
    pass


def _reject(token):
    raise _Invalid


def _bound(text):
    if len(text)>CAP:
        raise Exhausted("JSON text limit exceeded")
    quoted = slash = False
    depth = 0
    for ch in text:
        if quoted:
            if slash:
                slash = False
            elif ch=="\\":
                slash = True
            elif ch=='"':
                quoted = False
        elif ch=='"':
            quoted = True
        elif ch in "[{":
            depth += 1
            if depth>64:
                raise Exhausted("JSON nesting limit exceeded")
        elif ch in "]}":
            depth -= 1
            if depth<0:
                raise _Invalid


def _number(text):
    if len(text)>256:
        raise Exhausted("JSON number limit exceeded")
    try:
        return Decimal(text)
    except InvalidOperation:
        raise Unsupported("unrepresentable JSON number") from None


def _parse(text,numeric):
    _bound(text)
    # Decimal equality is needed only for comparing decoded values. For
    # syntax and name observations let the decoder check the number grammar.
    number = _number if numeric else lambda _: 0
    try:
        return json.loads(text,object_pairs_hook=_Object,parse_constant=_reject,
                          parse_int=number,parse_float=number)
    except json.JSONDecodeError:
        raise _Invalid from None
    except RecursionError:
        raise Exhausted("JSON nesting limit exceeded") from None


def syntax_bytes(data):
    if len(data)>CAP:
        raise Exhausted("JSON byte limit exceeded")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return True
    return test(text,{"model":"json-syntax"})


def _summary(root):
    """Build both policies together. Do not revisit a discarded subtree."""
    left = 4096
    repeated = False

    def scalar(s):
        if any(0xd800<=ord(ch)<=0xdfff for ch in s):
            raise Unsupported("unpaired surrogate in JSON value")

    def visit(v):
        nonlocal left,repeated
        left -= 1
        if left<0:
            raise Exhausted("JSON value limit exceeded")
        if type(v) is _Object:
            first,last = {},{}
            for k,item in v:
                scalar(k)
                a,b = visit(item)
                if k in first:
                    repeated = True
                else:
                    first[k] = a
                last[k] = b
            return ("object",first),("object",last)
        if type(v) is list:
            items = [visit(item) for item in v]
            return ("array",[a for a,_ in items]),("array",[b for _,b in items])
        if type(v) is str:
            scalar(v)
        value = (type(v),v)
        return value,value

    first,last = visit(root)
    return repeated,first!=last


def test(text,spec):
    model = spec["model"]
    try:
        root = _parse(text,model=="json-first-last")
    except _Invalid:
        if model=="json-syntax":
            return True
        raise Unsupported("malformed input for JSON value question") from None
    if model=="json-syntax":
        return False
    if model=="json-object":
        return type(root) is not _Object
    if model=="json-reserved":
        if type(root) is _Object:
            matches = [v for k,v in root if k==spec["field"]]
            if len(matches)==1 and type(matches[0]) is str:
                value = matches[0]
                return value.isascii() and value.lower()==spec["reserved"].lower()
        raise Unsupported("expected one string identifier")
    duplicates,conflict = _summary(root)
    if model=="json-duplicates":
        return duplicates
    if model=="json-first-last":
        return conflict
    raise Unsupported("unknown JSON question")


def sql_partition(flow,file,node,unit,plans):
    """Reuse searched CASE partitions over non-null Boolean columns."""
    from . import sql_case_influence, text_shape
    from .guards import _MAX_EVIDENCE, _MAX_PARAMS
    from .structure import position
    from .return_text import unknown

    axes,values,notes,names = sql_case_influence._prepare(flow,file,node,unit,"absent",plans)
    if len(names)>_MAX_PARAMS or len(notes)+1>_MAX_EVIDENCE:
        raise Exhausted("SQL text evidence limit exceeded")
    data = unknown()
    data.update(complete=True,status="solved",reasons=[],scope="composed-text",
                inputs=1<<len(names),steps=len(notes)+1,excluded=[],groups=[],
                assumptions=["PostgreSQL searched CASE over independent non-null boolean columns",
                             "standard string literals in one supplied projection without conversion"])
    data["evidence"] = [dict(file=file,role="selected read",**position(node)),*notes]
    data["parameters"] = []
    for i,n in enumerate(names):
        shift = axes[1][i]
        if shift!=1<<i:
            raise Unsupported("incompatible SQL column order")
        mask = axes[2][i].no
        changes = any((bits^(bits>>shift)) & mask for bits in values.values())
        data["parameters"].append(dict(**position(n),changesValue=changes,changesReach=False))
    observer = text_shape._Observation()
    observer.record(data,values)
    return data,observer
