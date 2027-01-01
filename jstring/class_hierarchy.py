"""Bounded inheritance graphs over one declaration scope. No compilation or module loading."""
from collections import Counter, OrderedDict
from copy import deepcopy
import re

from . import cpp_class_names, cpp_hierarchy as cpp
from .arguments import _at
from .decision_errors import Exhausted, Unsupported
from .model import children
from .predicates import parts

METRICS = ("depth","children")
POLICIES = ("concreteBases","parentDestructor","virtualDestructor","destructorAccess")
LANGS = ("java","python","javascript","typescript","tsx","arkts","cpp")
_NODES, _EDGES, _SLOTS = 64,128,256
_BUDGET = "class hierarchy limit exceeded"
_COMMON = ("closed ordinary class declarations within one source scope",
           "stable unqualified class names and well-formed declarations, no external rewriting")
_GRAPH = ("only explicit inheritance edges, no implicit root or external descendants",)
_CPP = ("C++23 ordinary non-virtual inheritance and void methods with zero parameters",
        "effective virtual slots without use, linkage or deletion claims")


def unknown(reason):
    return dict(kind="class-hierarchy",status="unsupported",complete=False,comparison="unknown",
                assumptions=[],reasons=[reason])


def _need(ok, reason="unsupported class declaration"):
    if not ok:
        raise Unsupported(reason)


def _limit(ok):
    if not ok:
        raise Exhausted(_BUDGET)


def _ident(node):
    _need(node and node.type in {"identifier","type_identifier"}
          and re.fullmatch(rb"[A-Za-z_][A-Za-z_0-9]{0,127}",node.text), "expected a simple class name")
    return node.text


def _header(node,lang):
    if lang=="cpp":
        return cpp.header(node)
    python = lang=="python"
    _need(node.type==("class_definition" if python else "class_declaration"))
    name = _ident(node.child_by_field_name("name"))
    seq = parts(node)
    _need(seq[0].type=="class" and seq[1]==node.child_by_field_name("name")
          and seq[-1]==node.child_by_field_name("body"))
    if python:
        _need(seq[-2].type==":" and len(seq) in (4,5)
              and all(c.type in ("pass_statement","function_definition") for c in children(seq[-1])))
        if len(seq)==4:
            return name,[],False
        _need(seq[2].type=="argument_list" and len(parts(seq[2]))==3)
        base = parts(seq[2])[1]
    else:
        _need(len(seq) in (3,4))
        if len(seq)==3:
            return name,[],False
        clause = seq[2]
        if lang=="java":
            _need(clause.type=="superclass")
        else:
            _need(clause.type=="class_heritage")
            if lang!="javascript":
                _need(len(children(clause))==1 and children(clause)[0].type=="extends_clause")
                clause = children(clause)[0]
        tokens = parts(clause)
        _need(len(tokens)==2 and tokens[0].type=="extends")
        base = tokens[1]
    return name,[_ident(base)],False


def _ordinary(nodes,lang):
    table = {}
    for index,node in enumerate(nodes):
        name,bases,final = _header(node,lang)
        _need(name not in table and len(set(bases))==len(bases),"duplicate class or base")
        _need(all(b in table for b in bases),"missing or unordered base declaration")
        table[name] = index
        yield node,name,[table[b] for b in bases],final,{}


def _build(file,root,lang,full):
    _limit(root.end_byte<=65536 and root.descendant_count<=8192)
    if lang=="cpp":
        _need(not any(x in root.text for x in (b"#",b"%:",b"??",b"\\",b"\0")),
              "preprocessed or escaped declarations")
    classes,positions,slots = [],{},{}
    edges = methods = 0
    nodes = children(root)
    extended = lang=="cpp" and any(c.type not in cpp.dt._RECORDS or not c.child_by_field_name("body") for c in nodes)
    entries = cpp_class_names.bind(root,file) if extended else _ordinary(nodes,lang)
    for node,name,parents,final,binding in entries:
        _limit(len(classes)<_NODES)
        edges += len(parents)
        _limit(edges<=_EDGES)
        positions[node.byte_range] = len(classes)
        if "forward" in binding:
            span = binding["forward"]["byteOffset"]
            positions[span["start"],span["end"]] = len(classes)
        row = dict(declaration=_at(file,node),parents=parents,classFinal=final,**binding)
        if full:
            row.update(cpp.members(file,node,name,slots))
            methods += len(row["methods"])
            _limit(methods<=_SLOTS)
        classes.append(row)
    return classes,positions,_evaluate(classes,full),extended


def _evaluate(classes,full):
    counts = Counter(index for row in classes for index in row["parents"])
    answers,states,closures = [],[],[]
    for i,row in enumerate(classes):
        bases = row["parents"]
        _need(not any(classes[j]["classFinal"] for j in bases),"cannot inherit a final class")
        answer = dict(depth=max((answers[j]["depth"]+1 for j in bases),default=0),children=counts[i])
        if full:
            closure = {i}
            for j in bases:
                _need(closure.isdisjoint(closures[j]),"repeated base subobject")
                closure.update(closures[j])
            closures.append(closure)
            parents = [states[j] for j in bases]
            state = cpp.derive(row,parents)
            states.append(state)
            answer.update(cpp.values(row,state,parents))
        answers.append(answer)
    return answers


def _comparison(model,answer,maximum):
    if model in METRICS:
        match = answer[model]>maximum
    elif model=="concreteBases":
        match = answer["concreteBases"]>1
    elif model=="destructorAccess":
        match = answer["diagnostic"]!="none"
    else:
        active = answer["children"]>0 if model=="parentDestructor" else answer["polymorphic"]
        match = active and not answer["virtualDestructor"]
    return "present" if match else "absent"


def _assumptions(full,extended):
    return list(_COMMON + _GRAPH + (_CPP if full else ()) + (cpp_class_names._EXTRA if extended else ()))


def describe(view,file,node,lang,*,contract):
    model = contract["model"]
    full = model in POLICIES
    try:
        _need(lang in LANGS and (not full or lang=="cpp"),"unsupported hierarchy language")
        root = view.evaluator.root_of(file)
        _need(root and (node.parent==root or lang=="cpp" and node.type in cpp.dt._RECORDS),
              "select a whole class declaration")
        cache = getattr(view,"_hierarchy_index",None)
        if cache is None:
            view._hierarchy_index = cache = OrderedDict()
        key = file,lang,full
        if key not in cache:
            if len(cache)>=16:
                cache.popitem(last=False)
            try:
                cache[key] = _build(file,root,lang,full)
            except (Unsupported,Exhausted,cpp.dt._Unknown) as exc:
                cache[key] = dict(unknown(str(exc)),status="exhausted" if isinstance(exc,Exhausted) else "unsupported")
        cache.move_to_end(key)
        index = cache[key]
        if isinstance(index,dict):
            return deepcopy(index)
        classes,positions,answers,extended = index
        _need(node.byte_range in positions,"select a whole class")
        i = positions[node.byte_range]
        answer = answers[i]
        return dict(kind="class-hierarchy",**contract,status="solved",complete=True,reasons=[],
                    comparison=_comparison(model,answer,contract.get("maximum")),assumptions=_assumptions(full,extended),
                    site=_at(file,node),selection=i,classes=deepcopy(classes),**answer)
    except Unsupported as exc:
        return unknown(str(exc))


def _proof(classes,lang,path,full,extended):
    from .review_inputs import _site
    from .review_queue import _clear
    if type(classes) is not list or not 1<=len(classes)<=_NODES:
        return False
    edges = methods = last = 0
    for i,row in enumerate(classes):
        if not _clear(row) or not _site(row.get("declaration")) or row["declaration"]["file"]!=path:
            return False
        offsets = row["declaration"]["byteOffset"]
        bases = row.get("parents")
        if (last>offsets["start"] or offsets["end"]>65536 or type(bases) is not list
                or len(bases)>(i if lang=="cpp" else 1) or any(type(n) is not int or not 0<=n<i for n in bases)
                or len(set(bases))!=len(bases) or type(row.get("classFinal")) is not bool
                or lang!="cpp" and row["classFinal"]):
            return False
        last = offsets["end"]
        edges += len(bases)
        if ("instance" in row or "forward" in row) and (not extended or not cpp_class_names.valid(row,i,path)):
            return False
        if edges>_EDGES:
            return False
        if not full:
            continue
        d, calls = row.get("destructor"),row.get("methods")
        if (not _clear(d) or d.get("access") not in ("public","private","protected")
                or d.get("form") not in ("implicit","defaulted","body","declared")
                or any(type(d.get(k)) is not bool for k in ("writtenOverride","writtenVirtual","writtenFinal"))
                or type(calls) is not list or len(calls)>_SLOTS-methods):
            return False
        methods += len(calls)
        if d["form"]=="implicit":
            if (d.get("site",False) is not None or d["access"]!="public" or d["writtenOverride"]
                    or d["writtenVirtual"] or d["writtenFinal"]):
                return False
        elif (not _site(d.get("site")) or d["site"]["file"]!=path
              or not offsets["start"]<d["site"]["byteOffset"]["start"]<d["site"]["byteOffset"]["end"]<last):
            return False
        seen = set()
        for slot in calls:
            if (type(slot) is not list or len(slot)!=5 or type(slot[0]) is not int
                    or not 0<=slot[0]<_SLOTS or slot[0] in seen or not all(type(v) is bool for v in slot[1:])):
                return False
            seen.add(slot[0])
    return True


def check(f,side,path):
    from .review_inputs import _site
    from .review_observations import _point
    if f.get("comparison")=="present":
        return "match",None
    if f.get("model") in ("ancestry","privateFields","parentCall"):
        from .java_ancestry import check as java_check
        return java_check(f,side,path)
    fail = "unverified",None
    model,maximum,i,lang = f.get("model"),f.get("maximum"),f.get("selection"),side["language"]
    full = model in POLICIES
    site,classes = f.get("site"),f.get("classes")
    extended = lang=="cpp" and f["assumptions"]==_assumptions(full,True)
    if (f.get("comparison")!="absent" or lang not in LANGS or f["assumptions"]!=_assumptions(full,extended)
            or (lang!="cpp" or "maximum" in f if full else
                model not in METRICS or type(maximum) is not int or not 0<=maximum<=65535)
            or not _point(side,path) or side.get("matchByteOffset")!=side["byteOffset"]
            or not _site(site) or site["line"]!=side["line"] or site["byteOffset"]!=side["byteOffset"]
            or not _proof(classes,lang,path,full,extended) or type(i) is not int
            or not 0<=i<len(classes) or site not in (classes[i]["declaration"],classes[i].get("forward"))):
        return fail
    try:
        answer = _evaluate(classes,full)[i]
    except Unsupported:
        return fail
    if (any(type(f.get(k)) is not type(v) or f[k]!=v for k,v in answer.items())
            or _comparison(model,answer,maximum)!="absent"):
        return fail
    return None,(model,maximum)
