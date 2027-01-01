"""Compare ordered explicit key assignments on the exact object reaching one call."""
from itertools import product
from math import prod

from . import shape_flow
from .arguments import _at
from .decision_errors import Exhausted, Unsupported
from .direct_calls import IndexLimit, Unresolved
from .event_order import _Unknown
from .shape_paths import FRAMES, LANGUAGES, OPERATIONS, Run
from .shape_schema import digest, limit, need
from .structure import SyntaxIndexExhausted

_ASSUMPTIONS = [shape_flow._NOTE,
    "plain mutable text-keyed mappings, no implicit effects, conversions, aliases or custom accessors",
    "key domains in declaration order, then boolean flags, final axis varies fastest",
    "only explicit direct writes to the observed mapping, including history before overwrites",
    "vary keys at fixed flags, compare corresponding writes, at least one changed key outside the allowed set"]
_NATIVE = ("c","cpp","rust")
_HANDLE_ASSUMPTIONS = [_ASSUMPTIONS[0],
    "declared constructor returns a fresh identity, scalar copies preserve identity",
    "declared writer assigns its second parameter as a text key on its first parameter only",
    "no hidden aliases, conversions, invalid handles, lifetime or encoding changes", *_ASSUMPTIONS[2:]]
_MAX_EVENTS = 512


def bind(obj):
    from .contracts import _array, _int, _require, _shape
    extra = {}
    if "handles" in obj:
        from .call_contexts import _IDENTIFIER
        roles = obj["handles"]
        _shape(roles,"create","write")
        _require(all(type(v) is str and _IDENTIFIER.fullmatch(v) for v in roles.values())
                 and roles["create"]!=roles["write"],"expected distinct handle operations")
        extra["handles"] = dict(roles)
    _shape(obj,"model","index","flow","keyInputs","allowedKeys",*extra)
    flow = shape_flow.bind(obj["flow"])

    def names(items,n):
        values = _array(items,n)
        _require(all(type(v) is str and len(v)<=128 and not any(0xd800<=ord(c)<=0xdfff for c in v)
                     for v in values) and len(set(values))==len(values),"expected distinct short key names")
        return list(values)

    axes = []
    for item in _array(obj["keyInputs"],4):
        _shape(item,"index","values")
        values = names(item["values"],8)
        _require(values,"expected a nonempty key domain")
        axes.append(dict(index=_int(item["index"],0,7),values=values))
    fixed = flow["booleanInputs"]
    ids = [a["index"] for a in axes]
    _require(ids and ids==sorted(set(ids)) and set(ids).isdisjoint(fixed),"expected distinct input positions")
    _require(prod(len(a["values"]) for a in axes)*(1<<len(fixed))<=32,"too many name combinations")
    return dict(model=obj["model"],index=_int(obj["index"],0,7),flow=flow,
                keyInputs=axes,allowedKeys=names(obj["allowedKeys"],32),**extra)


class _KeyRun(Run):
    def bindings(self,formals,indices):
        axes = self.contract["keyInputs"]
        slots = [axis["index"] for axis in axes]
        need(all(i<len(formals) for i in slots),"missing key parameter")
        self.recorded = 0
        for keys in product(*(a["values"] for a in axes)):
            names = {formals[i]:v for i,v in zip(slots,keys,strict=True)}
            for flags in super().bindings(formals,indices):
                self.log = []
                yield names | flags

    def observe_key(self,file,stmt,target,key):
        self.recorded += 1
        limit(self.recorded<=_MAX_EVENTS and len(self.log)<96)
        # Retain object references until projection. Values may be rebound and
        # two distinct mappings can have equal contents.
        self.log.append((target,key,_at(file,stmt)))


def _summary(routes,admitted,boolean_inputs):
    stride = 1<<len(boolean_inputs)
    first,reached,matching,witness = {},[],[],None
    for i,row in enumerate(routes):
        if not row["reached"]:
            continue
        reached.append(i)
        tags = [None if admitted[e["key"]] else e["key"] for e in row["events"]]
        sites = [e["site"] for e in row["events"]]
        other,pattern,addresses = first.setdefault(i%stride,(i,tags,sites))
        need(sites==addresses,"key choice also changes which writes reach the object")
        if tags!=pattern:
            matching.append(i)
            witness = witness or [other,i]
    need(reached,"no reached mapping argument")
    return dict(inputs=len(routes),reached=reached,matching=matching,witness=witness,
                comparison="present" if witness else "absent")


def describe(view,file,node,lang,*,contract):
    from .object_contract import unknown
    try:
        native = "handles" in contract
        if native:
            from .native_write_keys import NativeRun
            need(lang in _NATIVE,"unsupported handle language")
            run = NativeRun(view,file,node,lang,contract)
        else:
            need(lang in LANGUAGES,"unsupported mapping language")
            run = _KeyRun(view,file,node,lang,contract)
        rows,keys = [],{}
        for reached,root,hops,writes in run.rows():
            events = []
            if reached:
                need(type(root) is (object if native else dict),"expected a selected mapping")
                for target,key,site in run.log:
                    if target is root:
                        events.append(dict(site=site,key=keys.setdefault(key,len(keys))))
            rows.append(dict(reached=reached,helpers=hops,events=events))
        allowed = set(contract["allowedKeys"])
        admitted = [k in allowed for k in keys]
        flow,index = contract["flow"],contract["index"]
        answer = dict(kind="object-contract",model="write-keys",status="solved",complete=True,reasons=[],
                      index=index,flow=flow,assumptions=list(_HANDLE_ASSUMPTIONS if native else _ASSUMPTIONS),site=_at(file,node),
                      argument=_at(file,run.args[index]),helpers=run.helpers(),sourceSteps=run.steps,
                      keyPositions=[v["index"] for v in contract["keyInputs"]],
                      radices=[len(v["values"]) for v in contract["keyInputs"]],
                      admitted=admitted,routes=rows,policyTag=digest(contract),
                      **_summary(rows,admitted,flow["booleanInputs"]))
        if native:
            answer["storage"] = "handles"
        answer["evidenceTag"] = digest(answer)
        return answer
    except (Exhausted,IndexLimit,SyntaxIndexExhausted,RecursionError) as exc:
        return dict(unknown(str(exc) or "key history limit exceeded"),status="exhausted")
    except (Unsupported,Unresolved,_Unknown) as exc:
        return unknown(str(exc) or "unverified key history")


def brief(f):
    out = dict(radices=f["radices"],keyPositions=f["keyPositions"],witness=f["witness"],
               helpers=len(f["helpers"]),inputs=f["inputs"],reached=len(f["reached"]))
    if f["witness"]:
        a,b = (f["routes"][i]["events"] for i in f["witness"])
        event = next(x for x,y in zip(a,b,strict=True) if x["key"]!=y["key"] and
                     not (f["admitted"][x["key"]] and f["admitted"][y["key"]]))
        out["writeLine"] = event["site"]["line"]
    return out


def verify(f,side,path):
    from .review_inputs import _site, _member
    from .review_observations import _point
    from .review_queue import _clear
    native = side["language"] in _NATIVE
    need(f.get("storage")=="handles" if native else "storage" not in f and side["language"] in LANGUAGES)
    need(_point(side,path) and side.get("matchByteOffset")==side["byteOffset"]
         and _site(f.get("site")) and f["site"]["file"]==path and f["site"]["line"]==side["line"]
         and f["site"]["byteOffset"]==side["byteOffset"] and _member(f["site"],f.get("argument"))
         and f.get("assumptions")==(_HANDLE_ASSUMPTIONS if native else _ASSUMPTIONS) and type(f.get("index")) is int and 0<=f["index"]<=7
         and type(f.get("policyTag")) is str and len(f["policyTag"])==64)
    flags = shape_flow.bind(f["flow"])["booleanInputs"]
    ids,axes = f["keyPositions"],f["radices"]
    need(type(ids) is list and 1<=len(ids)<=4 and all(type(i) is int and 0<=i<8 for i in ids)
         and ids==sorted(set(ids)) and set(ids).isdisjoint(flags)
         and type(axes) is list and len(axes)==len(ids) and all(type(n) is int and 1<=n<=8 for n in axes))
    routes,helpers,admitted = f["routes"],f["helpers"],f["admitted"]
    need(type(helpers) is list and len(helpers)<=FRAMES and all(map(shape_flow._helper,helpers))
         and type(f["sourceSteps"]) is int and 0<f["sourceSteps"]<=OPERATIONS
         and type(routes) is list and len(routes)==prod(axes)*(1<<len(flags))<=32
         and type(admitted) is list and len(admitted)<=_MAX_EVENTS and all(type(a) is bool for a in admitted))
    used,keys,count = [],set(),0
    for row in routes:
        need(_clear(row) and type(row.get("helpers")) is list and len(used)+len(row["helpers"])<=FRAMES
             and all(type(i) is int and 0<=i<len(helpers) for i in row["helpers"])
             and type(row.get("reached")) is bool and type(row.get("events")) is list
             and len(row["events"])<=96 and (row["reached"] or not row["events"]))
        used.extend(row["helpers"])
        count += len(row["events"])
        need(count<=_MAX_EVENTS)
        for e in row["events"]:
            need(_clear(e) and _site(e.get("site")) and type(e.get("key")) is int
                 and 0<=e["key"]<=len(keys) and e["key"]<len(admitted))
            keys.add(e["key"])
    need(list(dict.fromkeys(used))==list(range(len(helpers))) and len(keys)==len(admitted))
    summary = _summary(routes,admitted,flags)
    need(summary["witness"] is None and type(f["inputs"]) is int and all(type(i) is int for i in f["reached"])
         and all(f[k]==v for k,v in summary.items())
         and f["evidenceTag"]==digest({k:v for k,v in f.items() if k!="evidenceTag"}))
    return f["model"],f["index"],f["policyTag"],ids,axes,flags
