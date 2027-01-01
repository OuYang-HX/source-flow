"""Conditional text provenance, keeping all fields of one invocation together."""
from hashlib import sha256
import json

from . import argument_language as words
from . import word_conditions as paths
from .argument_dependency import indices
from .callers import CallerIndexExhausted, CallerIndexUnavailable
from .decision_errors import Exhausted, Unsupported
from .direct_calls import IndexLimit, Unresolved
from .event_order import _Unknown
from .invocation_vectors import vectors
from .structure import SyntaxIndexExhausted, position
from .text_components import note
from .word_effects import _Effects, _need
from .word_influence import Inputs

_OPS = ("eq","starts","ends","contains")
_ROLE = ("copy of an input fragment into a selected field of the same invocation satisfying all tests, "
         "not implicit influence or equality of unrelated values")
_SCOPE = "snapshot-return-components"


def bind(obj):
    from .contracts import _array, _int, _require, _shape
    allowed = {"entry","entryFile","inputMask","outputMask","where","storage","letters","conditions","writes","guardInputs","receiver"}
    _require(obj.keys()<=allowed and all(type(k) is str for k in obj),"unexpected transfer option")
    base = {k:v for k,v in obj.items() if k not in {"outputMask","where"}}
    # Share the text boundary, storage and symbol validation without exposing
    # the hypothetical change question in this independent contract.
    bound = words.bind(dict(base,selection="sequence",question="changes",model="text"))
    result = {k:bound[k] for k in base}
    result["outputMask"] = _int(obj.get("outputMask"),1,255)
    tests = _array(obj.get("where"),8)
    _require(tests,"expected at least one destination test")
    detached = []
    for item in tests:
        _require(type(item) is dict,"expected a destination test")
        _shape(item,"argument","op","value")
        _int(item["argument"],0,7)
        value = item["value"]
        _require(type(item["op"]) is str and item["op"] in _OPS and type(value) is str
                 and 1<=len(value)<=16 and "\0" not in value
                 and not any(0xd800<=ord(c)<=0xdfff for c in value),"expected a bounded text test")
        detached.append(item.copy())
    return dict(result,where=detached)


def unknown(reason):
    return dict(kind="argument-transfer",status="unsupported",complete=False,comparison="unknown",
                assumptions=[],reasons=[reason])


def _extend(query,file,unit,node,roots,contract):
    patterns,local = paths.read_paths(query,file,unit,node,contract)
    tests = local["tests"]
    where = []
    for spec in contract["where"]:
        idx = spec["argument"]
        if idx>=len(roots):
            raise Unsupported("destination field outside the call")
        if len(tests)>=8:
            raise Exhausted("too many local and field tests")
        key = roots[idx]
        size = len(spec["value"])
        tests.append(dict(op=spec["op"],node=key,site=query.nodes[key]["site"],size=size))
        where.append(dict(argument=idx,op=spec["op"],size=size))
        patterns.patterns.append(spec["value"])
    # Local tests occupy the low bits. Only the last group of rows has
    # every field test true. A single gate preserves correlations.
    local["gate"] = local["gate"].rjust(1<<len(tests),"0")
    options = dict(contract,model="dfa",alphabet="",initial=0,transitions=[[0]],accepting="1")
    options,guards = paths.combined(options,local,patterns.patterns,unit.lang)
    return words._encode(query.callers.ev,query.nodes,options),guards,where


class _Transfer(_Effects):
    """The final tests apply to complete field expressions, not just formals."""
    def __init__(self,nodes,proof,guards,where,roots):
        _need(type(guards) is dict and type(guards.get("tests")) is list
              and type(guards.get("gate")) is str and type(where) is list
              and 1<=len(where)<=len(guards["tests"])<=8 and len(guards["gate"])<=256
              and type(proof) is dict and proof.get("accepting")=="1")
        self.first = len(guards["tests"])-len(where)
        self.where,self.roots,self.tests = where,roots,guards["tests"]
        super().__init__(nodes,proof,guards=guards)
        boundary = len(self.gate)-(1<<self.first)
        _need("1" not in self.gate[:boundary] and "1" in self.gate[boundary:])

    def valid_operand(self,index,key):
        if index<self.first:
            return super().valid_operand(index,key)
        condition = self.where[index-self.first]
        test = self.tests[index]
        return (type(condition) is dict and condition.keys()=={"argument","op","size"}
                and type(condition["argument"]) is int and 0<=condition["argument"]<len(self.roots)
                and type(condition["size"]) is int and condition["size"]==test["size"]
                and condition["op"] in _OPS and condition["op"]==test["op"] and key==self.roots[condition["argument"]]
                and test["site"]==self.nodes[key]["site"])


def _solve(nodes,roots,entry,outputs,where,proof,guards):
    targets = indices(outputs,len(roots))
    inputs = Inputs(nodes,entry)
    view = _Transfer(nodes,proof,guards,where,roots)
    origins,admitted,transferred = [],[],[]
    for code,repeated in vectors(view,roots,"field transfer"):
        # Existence of any admitted tuple is sufficient. Copies are fixed
        # for this binding and independent of the concrete word spelling.
        inputs.begin(code)
        masks = view.origins(code,roots,inputs.positions)
        row = [masks[key] for key in roots]
        use = view.outcome(roots,code,repeated)!="unreachable"
        origins.append(row)
        admitted.append(use)
        transferred.append(use and any(row[i]&inputs.mask for i in targets))
    _need(origins)
    return dict(**view.evidence(),origins=origins,admitted=admitted,transferred=transferred,callerCases=len(origins),
                usedMask=inputs.used,combinations=view.count,projectedStates=view.projected,
                transformations=view.max_maps,comparison="present" if any(transferred) else "absent")


def describe(callers,file,node,lang,*,contract):
    try:
        query,unit,_,roots,entry = words.trace(callers,file,node,lang,"sequence",contract)
        proof,guards,where = _extend(query,file,unit,node,roots,contract)
        result = _solve(query.nodes,roots,entry,contract["outputMask"],where,proof,guards)
    except (Exhausted,CallerIndexExhausted,IndexLimit,SyntaxIndexExhausted,words._Limit,RecursionError) as exc:
        return dict(unknown(str(exc) or "field transfer limit exceeded"),status="exhausted")
    except UnicodeError:
        return unknown("expected Unicode text")
    except (Unsupported,CallerIndexUnavailable,Unresolved,_Unknown) as exc:
        return unknown(str(exc) or "unsupported field transfer")
    policy = sha256(json.dumps(contract,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    notes = [_ROLE,words._DIRECT,note(lang),words.OPEN,
             "only the supplied input symbols" if "letters" in contract else "all ordinary text symbols"]
    extra = {}
    if query.current:
        query.current.evidence(extra,notes)
    if "conditions" in contract:
        paths.evidence(contract,extra,notes)
        notes.append(paths.NOTE)
        extra.update(conditions=contract["conditions"])
        if contract["conditions"]=="lengths":
            from .word_lengths import describe as lengths
            lengths(lang,extra,notes)
    if query.accumulators:
        from .accumulator_origins import assumption
        notes.append(assumption(lang))
        extra.update(storage="accumulators",returns="text")
        if query.local_writers:
            from .accumulator_writes import NOTE
            extra.update(writes="local")
            notes.append(NOTE)
    return dict(result,**extra,**entry,kind="argument-transfer",scope=_SCOPE,status="solved",
                complete=True,reasons=[],assumptions=notes,policy=policy,outputMask=contract["outputMask"],
                where=where,guards=guards,proof=proof,site=dict(file=file,**position(node)),
                root=0,roots=list(roots),nodes=query.nodes,invocations=query.invocations,
                indexUsed=query.indexed,openParameters=query.open_parameters)


def check(f,side,path):
    from .review_dependency import _inside
    from .review_inputs import _graph, _site
    from .review_queue import _clear
    if f.get("comparison")=="present":
        return "match",None
    fail = "unverified",None
    site,key,roots,nodes = (f.get(k) for k in ("site","policy","roots","nodes"))
    notes = f["assumptions"]
    if (f.get("comparison")!="absent" or f.get("scope")!=_SCOPE
            or not _site(site) or site["file"]!=path or site["line"]!=side.get("line")
            or site["byteOffset"]!=side.get("byteOffset") or site["byteOffset"]!=side.get("matchByteOffset")
            or type(key) is not str or len(key)!=64 or any(c not in "0123456789abcdef" for c in key)
            or not all(v in notes for v in (_ROLE,words._DIRECT,words.OPEN))
            or not _inside(f.get("entry"),f.get("parameters")) or type(nodes) is not list
            or type(roots) is not list or not 1<=len(roots)<=8 or roots[0]!=0
            or not all(type(i) is int and 0<=i<len(nodes) and _clear(nodes[i]) for i in roots)
            or not _inside(site,[nodes[i].get("site") for i in roots])
            or (all_roots := paths.proof_roots(f,roots)) is None
            or _graph(f,path,nodes[0]["site"]["byteOffset"],roots=all_roots,dependency=True)
            or not all(type(f.get(k)) is int for k in ("inputMask","outputMask","callerCases","usedMask",
                                                       "combinations","projectedStates","transformations"))
            or not 1<=f["callerCases"]<=64
            or any(type(f.get(k)) is not list or len(f[k])!=f["callerCases"]
                   for k in ("admitted","transferred","origins"))
            or any(type(v) is not bool for k in ("admitted","transferred") for v in f[k])
            or any(type(row) is not list or len(row)!=len(roots) or any(type(x) is not int for x in row)
                   for row in f["origins"])):
        return fail
    if "receiver" in f or "receiverSite" in f or side.get("language")=="java":
        from .current_instance import valid as valid_receiver
        if not valid_receiver(f,side,path):
            return fail
    if "storage" in f or "returns" in f:
        from .accumulator_origins import assumption
        if (f.get("storage")!="accumulators" or f.get("returns")!="text"
                or assumption(side["language"]) not in notes):
            return fail
    try:
        result = _solve(nodes,roots,f,f["outputMask"],f.get("where"),f.get("proof"),f.get("guards"))
    except (Exhausted,Unsupported,RecursionError):
        return fail
    local = f["guards"]["tests"][:-len(f["where"])]
    if ("conditions" in f or local or paths.NOTE in notes or "lengthUnit" in f):
        from .word_lengths import validate as validate_lengths
        if (f.get("conditions") not in ("local","lengths") or paths.NOTE not in notes
                or not validate_lengths(f,side["language"],local)
                or any(t["site"]["file"]!=path or t["site"]["byteOffset"]["end"]>site["byteOffset"]["start"]
                       or nodes[t["node"]]["site"]["file"]!=path for t in local)):
            return fail
    if any(f.get(k)!=v for k,v in result.items()):
        return fail
    return None,(key,f["entry"]["file"],len(f["parameters"]),f["inputMask"],f["outputMask"])
