"""Determine if an observed integer result can leave its scope unchecked."""
import re

from . import result_paths, range_targets
from .argument_sources import _LANGUAGES
from .arguments import _at
from .decision_errors import Exhausted, Unsupported
from .direct_calls import Unresolved
from .event_order import _Unknown
from .handle_syntax import call
from .range_program import need
from .result_events import Program
from .shape_schema import digest
from .structure import FUNCTIONS


def bind(obj):
    from .contracts import _require
    _require(obj.get("property")=="unchecked" and obj.keys()<={"property","receiver","callers"}
             and ("callers" not in obj or obj["callers"]=="snapshot"),
             "expected an unchecked result question")
    range_targets.validate(obj)
    return dict(obj)


def unknown(reason):
    return dict(kind="result-use",status="unsupported",complete=False,comparison="unknown",
                reasons=[reason],assumptions=[],checks=[],uncheckedExits=[],copies=[])


def _notes(policy):
    extra = []
    if "callers" in policy:
        from .result_callers import NOTE
        extra.append(NOTE)
    return extra+["the selected call has just returned a plain integer, no aliases or hidden writes",
            "ordinary integer locals and by-value copies, structural paths to first explicit check or loss",
            "an if comparison to an integer literal counts, handling and feasibility are not assessed"
           ]+([range_targets.NOTE] if "receiver" in policy else [])


def _tag(f):
    base = [f.get(k) for k in ("site","policy","target","arity","receiverSite","slots","events")]
    return digest(base+[f["frames"]] if "frames" in f else base)


def describe(flow,file,node,unit,*,contract):
    try:
        lang = unit.lang
        need(lang in _LANGUAGES and unit.node.type in FUNCTIONS,"expected an ordinary procedure")
        result_paths.limit(unit.node.descendant_count<=4096 and unit.node.end_byte-unit.node.start_byte<=262144)
        extra = {}
        if "receiver" in contract:
            _,args,receiver = range_targets.qualified(node,lang,unit.node)
            extra["receiverSite"] = receiver
            target = receiver["identity"]
        else:
            name,args = call(node,lang)
            target = digest([name.decode("ascii")])
        if "callers" in contract:
            from .result_callers import capture
            answer = capture(flow,file,node,unit,contract)
        else:
            ir = unit.ir
            result_paths.limit(not ir.exhausted)
            if ir.reasons:
                raise Unsupported(ir.reasons[0])
            program = Program(ir,node)
            answer = result_paths.solve(program,len(ir.slots))
            extra.update(slots=len(ir.slots),events=program.events)
        f = dict(**answer,**extra,kind="result-use",status="solved",complete=True,assumptions=_notes(contract),
                 reasons=[],policy=contract,site=_at(file,node),
                 target=target,arity=len(args))
        f["resultTag"] = _tag(f)
        return f
    except (Unsupported,Unresolved,_Unknown) as exc:
        return unknown(str(exc) or "unsupported result obligation")
    except (Exhausted,RecursionError) as exc:
        return dict(unknown(str(exc) or "result nesting limit exceeded"),status="exhausted")


def check(f,side,path):
    from .review_inputs import _site
    fail = "unverified",None
    if f.get("comparison")=="present":
        return "unchecked",None
    try:
        policy = bind(f["policy"])
        site,target,arity = f["site"],f["target"],f["arity"]
        lang = side["language"]
        need(lang in _LANGUAGES and f["assumptions"]==_notes(policy) and _site(site) and site["file"]==path
             and site["byteOffset"]==side["byteOffset"] and site["line"]==side["line"]
             and type(arity) is int and 0<=arity<=64 and type(target) is str and re.fullmatch("[a-f0-9]{64}",target)
             and f["resultTag"]==_tag(f))
        receiver = range_targets.verify(f,site,path,policy,lang)
        need(not receiver or receiver["identity"]==target)
        need(("callers" in policy)==("frames" in f))
        model = None
        if "frames" in f:
            from .result_callers import replay
            need(not {"slots","events"} & f.keys())
            outcome,model = replay(f)
        else:
            proof = result_paths.Replay(f["events"],path)
            outcome = result_paths.solve(proof,f["slots"])
            a,b = proof.events[0]["at"]["byteOffset"],site["byteOffset"]
            need(a["start"]<=b["start"]<b["end"]<=a["end"])
        need(outcome["comparison"]=="absent" and digest(outcome)==digest({k:f[k] for k in outcome}))
        return None,(policy,target,arity,model)
    except (ValueError,KeyError,TypeError,AttributeError,IndexError,RecursionError):
        return fail
