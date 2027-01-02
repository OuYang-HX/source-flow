"""When is this exact read or call evaluated inside a Boolean expression?"""
import re

from . import boolean_expression as syntax, range_targets
from .argument_sources import _CALL
from .arguments import _at
from .boolean_contract import _public, _read
from .boolean_domain import _domain, _evaluate, _witness
from .decision_errors import Exhausted, Unsupported, strict_decisions
from .direct_calls import Unresolved
from .event_order import _Unknown
from .handle_syntax import call
from .ir import contains
from .predicates import parts
from .range_program import need
from .shape_schema import digest

_NOTES = ["independent primitive Boolean parameters in declaration order, ordinary entry, no hidden effects",
          "evaluate only the selected occurrence, earlier operands and argument reads complete normally",
          "last input varies fastest, false then true, no preprocessing or overloaded operators"]
_SHORT = {"and":True,"&&":True,"or":False,"||":False}
_EAGER = {"==","!=","===","!==","&","|","^"}


def bind(obj):
    from .contracts import _require
    _require(obj.get("inputs")=="parameters" and "expected" in obj
             and obj.keys()<={"inputs","expected","receiver","scope"} and ("scope" not in obj or obj["scope"]=="function"),"expected a Boolean parameter condition")
    range_targets.validate(obj)
    expected,_ = _read(obj["expected"],False)
    return dict(obj,expected=_public(expected))


def unknown(reason):
    return dict(kind="evaluation-gate",status="unsupported",complete=False,assumptions=[],
                comparison="unknown",reasons=[reason])


def _reads(flow,file,node,unit,policy,decls):
    test,_,reads = syntax.parse_condition(flow,file,unit.lang,node,decls)
    if "scope" in policy:
        need(all(unit.ir.bindings.declaration(site)==decls[i] for i,site in reads),"unresolved Boolean binding")
    return test,reads


def _subject(flow,file,node,unit,policy,decls):
    lang = unit.lang
    if "receiver" in policy:
        _,args,receiver = range_targets.qualified(node,lang,unit.node)
        extra = dict(receiverSite=receiver)
        key = receiver["identity"]
    elif node.type=="identifier":
        _,uses = _reads(flow,file,node,unit,policy,decls)
        return dict(operand="input",index=uses[0][0])
    else:
        need(node.type in _CALL,"expected one complete Boolean read or call")
        name,args = call(node,lang)
        need(all(p.text!=name for p in decls),"shadowed observation")
        extra,key = {},digest([name.decode("ascii")])
    # Invocation requires evaluable arguments. Do not look inside the callee.
    required = set()
    for arg in args:
        _,reads = _reads(flow,file,arg,unit,policy,decls)
        required.update(i for i,_ in reads)
    if "scope" in policy:
        extra.update(argumentSlots=sorted(required))
    return dict(operand="call",arity=len(args),identity=key,**extra)


def _step(parent,child,lang):
    items = parts(parent)
    kind = parent.type
    if kind=="parenthesized_expression" and len(items)==3 and items[1]==child:
        return None
    if kind in ("unary_expression","not_operator"):
        need(len(items)==2 and items[0].type in ("!","not") and items[1]==child)
        return None
    if kind in ("ternary_expression","conditional_expression"):
        need(len(items)==5 and child in (items[0],items[2],items[4]),"expected an ordinary conditional")
        head,yes,no = (items[2],items[0],items[4]) if lang=="python" else (items[0],items[2],items[4])
        return None if child==head else (head,child==yes)
    need(kind in ("boolean_operator","comparison_operator","binary_expression") and len(items)==3
         and child in (items[0],items[2]),"unsupported evaluation context")
    left,op,right = items
    need(op.type in _SHORT or op.type in _EAGER,"unsupported evaluation operator")
    if op.type in ("&","|","^"):
        need(lang in ("c","cpp","java","rust","python"),"expected eager Boolean operands")
    if child==right:
        return left,_SHORT.get(op.type)
    return None


def _capture(flow,file,node,unit,policy):
    extra = {}
    if "scope" in policy:
        from .gate_flow import capture
        root,decls,slots,extra = capture(flow,file,node,unit)
    else:
        root,decls = syntax.scope(flow,file,None,unit,None)
        slots = decls
    need(contains(root,node),"expected an operand inside the selected host")
    subject = _subject(flow,file,node,unit,policy,slots)
    gates,current = [],node
    for _ in range(65):
        if current==root:
            break
        entry = _step(current.parent,current,unit.lang)
        if entry is not None:
            guard,truth = entry
            tree,reads = _reads(flow,file,guard,unit,policy,slots)
            if truth is not None:
                gates.append(dict(site=_at(file,guard),required=truth,test=_public(tree),
                                  reads=[dict(index=i,**_at(file,n)) for i,n in reads]))
        current = current.parent
    else:
        raise Exhausted("evaluation context depth exceeded")
    return dict(site=_at(file,node),expression=_at(file,root),declarations=[_at(file,p) for p in decls],
                inputCount=len(decls),gates=gates[::-1],**subject,**extra)


def _inside(scope,p):
    from .review_inputs import _site
    return (_site(p) and p["file"]==scope["file"] and
            scope["byteOffset"]["start"]<=p["byteOffset"]["start"]<p["byteOffset"]["end"]<=scope["byteOffset"]["end"])


def _answer(f,policy,lang):
    from .review_inputs import _site
    count,decls = f["inputCount"],f["declarations"]
    site,expr,gates = f["site"],f["expression"],f["gates"]
    need(lang in syntax._ROOT and type(count) is int and 1<=count<=16 and type(decls) is list and len(decls)==count
         and _site(expr) and _inside(expr,site) and type(gates) is list and len(gates)<=64)
    path = site["file"]
    end = 0
    for p in decls:
        need(_site(p) and p["file"]==path and end<=p["byteOffset"]["start"])
        end = p["byteOffset"]["end"]
    need(end<=expr["byteOffset"]["start"])
    receiver = range_targets.verify(f,site,path,policy,lang)
    scoped = "scope" in policy
    need(scoped==("prefix" in f)==("locals" in f))
    total = count+len(f["locals"]) if scoped else count
    if f["operand"]=="input":
        need(not receiver and type(f["index"]) is int and 0<=f["index"]<total
             and not {"identity","arity"} & f.keys())
    else:
        need(f["operand"]=="call" and type(f["arity"]) is int and 0<=f["arity"]<=64 and "index" not in f
             and type(f["identity"]) is str and re.fullmatch("[a-f0-9]{64}",f["identity"])
             and (not receiver or receiver["identity"]==f["identity"]))
    radices,strides,columns,full = _domain((False,)*count)
    expected,ids = _read(policy["expected"],False)
    need(all(i<count for i in ids),"missing expected parameter")
    wanted = _evaluate(expected,columns,full).yes
    reached,defined = full,[full]*count
    if scoped:
        from .gate_flow import arrive
        columns,defined,reached = arrive(f,columns,full)
    arrived = reached
    spans = []
    for gate in gates:
        at,required,uses = gate["site"],gate["required"],gate["reads"]
        need(_inside(expr,at) and type(required) is bool and type(uses) is list)
        a,b = (at["byteOffset"][k] for k in ("start","end"))
        need(b<=site["byteOffset"]["start"] or site["byteOffset"]["end"]<=a)
        need(all(b<=left or right<=a for left,right in spans))
        spans.append((a,b))
        tree,used = _read(gate["test"],False)
        need(len(used)==len(uses) and all(i<total and not reached & ~defined[i] for i in used),
             "uninitialized Boolean gate")
        previous = a
        for i,p in zip(used,uses,strict=True):
            need(_inside(at,p) and type(p["index"]) is int and p["index"]==i and previous<=p["byteOffset"]["start"])
            previous = p["byteOffset"]["end"]
        value = _evaluate(tree,columns,full)
        reached &= value.yes if required else value.no
    summary = {}
    if scoped:
        required = [f["index"]] if f["operand"]=="input" else f["argumentSlots"]
        need(type(required) is list and all(type(k) is int and 0<=k<total and not reached & ~defined[k]
                                           for k in required),"uninitialized observation input")
        summary.update(arrived=arrived.bit_count(),prefixSteps=len(f["prefix"]))
    extra,missed = reached & ~wanted,wanted & ~reached
    return dict(**summary,rows=full.bit_length(),reached=reached.bit_count(),different=(reached^wanted).bit_count(),
                extra=extra.bit_count(),missed=missed.bit_count(),comparison="present" if extra or missed else "absent",
                firstExtra=_witness(extra,strides,radices),firstMissed=_witness(missed,strides,radices))


def _notes(policy):
    notes = _NOTES+([range_targets.NOTE] if "receiver" in policy else [])
    if "scope" in policy:
        from .gate_flow import NOTE
        notes.append(NOTE)
    return notes


def describe(flow,file,node,unit,*,contract):
    try:
        with strict_decisions():
            data = _capture(flow,file,node,unit,contract)
            answer = _answer(data,contract,unit.lang)
        f = dict(kind="evaluation-gate",status="solved",complete=True,assumptions=_notes(contract),
                 policy=contract,reasons=[],**data,**answer)
        f["evidenceTag"] = digest(f)
        return f
    except (Exhausted,RecursionError) as exc:
        return dict(unknown(str(exc) or "Boolean gate nesting limit exceeded"),status="exhausted")
    except (Unsupported,_Unknown,Unresolved) as exc:
        return unknown(str(exc) or "unverified Boolean evaluation")


def check(f,side,path):
    if f.get("comparison")=="present":
        return "different",None
    try:
        policy = bind(f["policy"])
        need(f["site"]["file"]==path and f["site"]["byteOffset"]==side["byteOffset"]
             and f["site"]["line"]==side["line"] and f["assumptions"]==_notes(policy)
             and f["evidenceTag"]==digest({k:v for k,v in f.items() if k!="evidenceTag"}))
        answer = _answer(f,policy,side["language"])
        need(answer["comparison"]=="absent" and digest(answer)==digest({k:f[k] for k in answer}))
        return None,(policy,f["inputCount"],f["operand"],f.get("identity"),f.get("arity"),f.get("index"))
    except (ValueError,KeyError,TypeError,IndexError,AttributeError,RecursionError):
        return "unverified",None
