"""A selected array read or projection viewed through a marker-delimited window."""
from . import sequence_state
from .arguments import _at
from .decision_errors import Exhausted, Unsupported
from .shape_schema import digest

NOTE = "first marker in the supplied element window, using zero-based offsets"
COUNT = "the supplied count cell denotes payload units before the marker"


def bind(obj):
    from .contracts import _int, _require, _shape
    model = obj.get("model")
    _require(type(model) is str and model in ("terminated","counted"),"expected terminated or counted")
    fields = ["model","start","marker"]
    if "selection" in obj:
        _require(obj["selection"]=="argument","expected an argument selection")
        fields.append("selection")
        if "branches" in obj:
            _require(obj["branches"] in ("zero-tests","booleans"),"expected zero-tests or booleans")
            fields.append("branches")
    if model=="counted":
        _require(("countIndex" in obj)!=("countArgument" in obj),"expected one count source")
        if "countArgument" in obj:
            _require("selection" in obj,"count argument requires an argument selection")
            _int(obj["countArgument"],high=15)
            fields.append("countArgument")
        else:
            fields.append("countIndex")
    if "extent" in obj:
        fields.append("extent")
    if "helpers" in obj:
        _require(obj["helpers"]=="locals","expected direct local sequence helpers")
        fields.append("helpers")
    _shape(obj,*fields)
    _int(obj["marker"],high=32767)
    _int(obj["start"],high=63)
    if "countIndex" in obj:
        _int(obj["countIndex"],high=63)
    if "extent" in obj:
        _int(obj["extent"],1,64)
    return dict(obj)


def unknown(reason,status="unsupported"):
    return dict(kind="sequence-boundary",complete=False,status=status,comparison="unknown",
                assumptions=[],reasons=[reason])


def _positions(values,start,extent,marker):
    return [i for i,v in enumerate(values[start:start+extent]) if v==marker]


def _relation(first,declared):
    if first is None:
        return "missing"
    if declared is None or first==declared:
        return "aligned"
    return "early" if first<declared else "late"


def describe(flow,file,node,unit,*,contract,_prefix=None):
    if "branches" in contract:
        from . import storage_branches
        arglist = node.parent
        call = arglist.parent if arglist else None
        if not call or unit.lang=="sql":
            return unknown("expected an argument in an ordinary procedure")
        settings = {k:v for k,v in contract.items() if k!="branches"}

        def one(prefix):
            return describe(flow,file,node,unit,contract=settings,_prefix=prefix)
        return storage_branches.describe(unit.node,unit.lang,call.parent,node,"sequence-boundary",one,unknown,contract["branches"],flow,file)
    if "selection" in contract or "helpers" in contract:
        try:
            if "selection" in contract:
                from .sequence_argument import recover
                data = recover(flow,file,node,unit,contract,_prefix)
            else:
                from .sequence_helpers import recover
                data = recover(flow,file,node,unit)
        except (Unsupported,Exhausted) as exc:
            return unknown(str(exc),exc.reason.value)
    else:
        data = sequence_state.describe(flow,file,node,unit)
    if not data["complete"]:
        return unknown(data["reasons"][0],data["status"])
    length = data["length"]
    start,marker = contract["start"],contract["marker"]
    extent = contract.get("extent",length-start)
    index = contract.get("countIndex")
    if extent<1 or start+extent>length or index is not None and index>=length:
        return unknown("declared sequence window or count cell outside recovered storage")
    offsets = _positions(data["final"],start,extent,marker)
    first = offsets[0] if offsets else None
    declared = data["final"][index] if index is not None else data.get("argument",{}).get("declared")
    relation = _relation(first,declared)
    notes = list(data["assumptions"])+[NOTE]
    if index is not None:
        notes.append(COUNT)
    elif "countArgument" in contract:
        from .sequence_argument import COUNT as argument_count
        notes.append(argument_count)
    result = dict(kind="sequence-boundary",status="solved",complete=True,reasons=[],assumptions=notes,
                  comparison="absent" if relation=="aligned" else "present",relation=relation,
                  model=contract["model"],marker=marker,start=start,extent=extent,length=length,
                  countIndex=index,declared=declared,offsets=offsets,first=first,storage=data["storage"],
                  site=_at(file,node),policy=dict(contract))
    if "helpers" in contract:
        result.update(helpers="locals",calls=data["calls"])
    if "selection" in contract:
        result.update(data["argument"])
    if data["storage"]!="projection":
        before = _positions(data["initial"],start,extent,marker)
        result.update(initialFirst=before[0] if before else None,allocation=data["allocation"],
                      aliasDeclarations=data["aliasDeclarations"],writes=data["writes"])
    result["evidenceTag"] = digest(result)
    return result


def check(f,side,path):
    from .review_inputs import _site
    from .review_observations import _point
    from .review_queue import _rows
    from .sequence_cells import _MODES

    if "branches" in f:
        from . import storage_branches
        return storage_branches.check(f,side,path,check)
    if f.get("comparison")!="absent":
        return ("boundary" if f.get("comparison")=="present" else "unknown"),None
    bad = "unverified",None
    try:
        if type(f.get("policy")) is not dict:
            return bad
        config = bind(f["policy"])
        n = f["length"]
        start = config["start"]
        if type(n) is not int or not 1<=n<=64:
            return bad
        extent = config.get("extent",n-start)
        offsets = f["offsets"]
        lang = side["language"]
        index = config.get("countIndex")
        declared = f["declared"]
        notes = sequence_state._assumptions(lang)
        if "helpers" in config:
            from .sequence_helpers import NOTE as helper_note
            notes.append(helper_note)
            if lang=="sql" or type(f["calls"]) is not list or len(f["calls"])>32:
                return bad
            prior = 0
            for call in f["calls"]:
                if (type(call) is not dict or type(call["depth"]) is not int
                        or not 1<=call["depth"]<=min(8,prior+1) or type(call["arguments"]) is not list
                        or not 1<=len(call["arguments"])<=8
                        or not all(k in ("integer","shared","native","copy","borrow") for k in call["arguments"])
                        or not all(_site(call[k]) and call[k]["file"]==path for k in ("site","target"))):
                    return bad
                prior = call["depth"]
        elif "helpers" in f or "calls" in f:
            return bad
        count_note = [COUNT] if index is not None else []
        if "selection" in config:
            from . import sequence_argument
            if lang=="sql" or not sequence_argument.valid(f,config,path):
                return bad
            notes.append(sequence_argument.NOTE)
            if "countArgument" in config:
                count_note.append(sequence_argument.COUNT)
        elif any(k in f for k in ("selection","call","argumentIndex","argumentCount","countArgument","countSite")):
            return bad
        if (any(f[k]!=v or type(f[k]) is not type(v) for k,v in config.items())
                or f["countIndex"]!=index or type(f["extent"]) is not int or f["extent"]!=extent
                or extent<=0 or start+extent>n or not _rows(offsets,extent) or not offsets
                or type(f["first"]) is not int or f["first"]!=offsets[0] or f["relation"]!="aligned"
                or not _site(f["site"]) or f["site"]["file"]!=path
                or f["site"]["byteOffset"]!=side["byteOffset"]
                or f["assumptions"]!=notes+[NOTE]+count_note):
            return bad
        if index is None and "countArgument" not in config:
            if declared is not None:
                return bad
        elif (index is not None and index>=n) or type(declared) is not int or declared!=offsets[0]:
            return bad
        if lang=="sql":
            if f["storage"]!="projection" or any(k in f for k in ("initialFirst","allocation","writes","aliasDeclarations")):
                return bad
        else:
            if (f["storage"] not in _MODES[lang] or not _site(f["allocation"]) or f["allocation"]["file"]!=path
                    or f["initialFirst"] is not None and
                    (type(f["initialFirst"]) is not int or not 0<=f["initialFirst"]<extent)):
                return bad
            for key in ("writes","aliasDeclarations"):
                if type(f[key]) is not list or len(f[key])>128 or not all(_point(p,path) for p in f[key]):
                    return bad
        if f["evidenceTag"]!=digest({k:v for k,v in f.items() if k!="evidenceTag"}):
            return bad
        return None,(f["storage"],config)
    except (KeyError,TypeError,ValueError,RecursionError):
        return bad
