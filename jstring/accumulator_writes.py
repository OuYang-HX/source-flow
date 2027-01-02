"""Ordered append summaries specialized by receiver role, independent of actual text."""
from dataclasses import dataclass

from . import accumulator_origins as local
from .argument_returns import _scope
from .argument_sources import _CALL, _at
from .decision_errors import Exhausted
from .handle_syntax import call
from .name_checks import _ECMA, _TS, _name
from .operand_cells import _need
from .operand_effects import _body
from .scalar import _parts as parts
from .text_locals import _declaration
from .ticket_returns import _binding, _one

NOTE = "same-file synchronous helpers may append to explicit receivers only, no other effects or escapes"
SNAPSHOT = "linked synchronous append helpers, explicit receiver positions, no hidden effects or escapes"
_SHAPE = "expected ordinary text writers and positional operands"
_LIMIT = "text writer limit exceeded"


def _limit(ok):
    if not ok:
        raise Exhausted(_LIMIT)


@dataclass(frozen=True, slots=True)
class _Append:
    dest: int
    terms: tuple
    path: tuple


def _type(hint, receiver, lang):
    if hint is None:
        _need(lang!="java",_SHAPE)
        return
    token = hint.text.lstrip(b":").strip()
    if lang=="java":
        options = (b"StringBuilder",b"java.lang.StringBuilder") if receiver else (b"String",b"java.lang.String")
        _need(token in options,_SHAPE)
    elif lang in _TS:
        _need(token==(b"string[]" if receiver else b"string"),_SHAPE)
    else:
        _need(False,_SHAPE)


def _operand(q, node, unit, env, depth=0):
    """An integer denotes one receiver formal. A tuple is an ordered list of scalar leaves."""
    _limit(depth<=32)
    q.spend()
    if node.type=="identifier":
        slot = unit.bindings.declaration(node)
        _need(slot in env,_SHAPE)
        return env[slot]
    if node.type=="parenthesized_expression":
        return _operand(q,_one(node),unit,env,depth+1)
    if node.type in ("binary_operator","binary_expression"):
        row = parts(node)
        _need(len(row)==3 and row[1].type=="+",_SHAPE)
        left,right = (_operand(q,n,unit,env,depth+1) for n in (row[0],row[2]))
        _need(type(left) is type(right) is tuple,_SHAPE)
        _limit(len(left)+len(right)<=local._TERMS)
        return left+right
    _need(q.literal(node,unit.lang)=="string",_SHAPE)
    if q.writer_literals is not None:
        q.writer_literals[node] = unit.node
    return (node,)


def writer_call(q,owner,node):
    if not local.candidate(node):
        return True
    if q.writer_literals is None:
        return False
    # Only a resolved, unshadowed class or module name may introduce a
    # qualified writer. A local reference must have a known append operation.
    receiver,_,_ = local._member(node,owner.lang)
    return receiver.type=="identifier" and not owner.bindings.declaration(receiver)


def _target(q, owner, node):
    if q.writer_literals is not None:
        target = q.text_links.resolve(owner,node)
        _need(target.unit!=q.unit.node and 1<=len(target.arguments)<=8,_SHAPE)
        return target
    name,args = call(node,owner.lang)
    fn = node.child_by_field_name("name" if owner.lang=="java" else "function")
    _need(not owner.bindings.issues and not owner.bindings.declaration(fn)
          and 1<=len(args)<=8,_SHAPE)
    links = getattr(q,"text_links",None)
    target = links.resolve(owner,node) if links else q.callers.resolver.resolve(q.file,node)
    _need(target.file==q.file and target.unit!=q.unit.node and target.arguments==args
          and len(args)==len(target.params),_SHAPE)
    if not links:
        _scope(q,q.file,owner,target,name)
    return target


def _apply(q, entries, actual):
    for item in entries:
        dest = actual[item.dest]
        _need(type(dest) is int,_SHAPE)
        terms = []
        for term in item.terms:
            projected = actual[term] if type(term) is int else (term,)
            _need(type(projected) is tuple,_SHAPE)
            _limit(len(terms)+len(projected)<=local._TERMS)
            q.spend(1+len(projected))
            terms.extend(projected)
        yield _Append(dest,tuple(terms),item.path)


def _summary(q, target, actual, active=()):
    proc = target.unit
    _need(proc not in active,"recursive text writer")
    _limit(len(active)<6)
    roles = tuple(type(x) is int for x in actual)
    key = proc,roles
    if key in q.text_writers:
        entries = q.text_writers[key]
        _limit(len(active)+max(len(entry.path) for entry in entries)<=6)
        return entries
    lang = q.unit.lang
    unit = q.callers.unit_for(proc,lang)
    _need(not unit.bindings.issues and q.signature(target.file,unit,component_storage=True)==target.params,_SHAPE)
    if lang=="java":
        _need(b"\\u" not in proc.text,_SHAPE)
    env = {}
    for i,(param,receiver) in enumerate(zip(target.params,roles,strict=True)):
        _binding(_name(param),lang)
        parent = param.parent
        if lang=="java" or lang in _TS or parent.type=="typed_parameter":
            _need(parent.child_by_field_name("dimensions") is None,_SHAPE)
            hint = parent.child_by_field_name("type")
            _type(hint,receiver,lang)
            if lang=="java" and receiver and q.writer_literals is not None:
                symbols = q.callers.resolver._index("java")
                cls = symbols.owner(target.file,proc)
                _need(not symbols._incomplete and not isinstance(cls,str)
                      and symbols.is_jdk_builder(cls,hint.text.decode()),_SHAPE)
        env[param] = i if receiver else (i,)
    writes = []
    for stmt in _body(proc,lang,linked=q.text_links is not None):
        q.spend()
        node = _one(stmt) if stmt.type=="expression_statement" else stmt
        if node.type not in _CALL:
            name,expr,hint = _declaration(stmt,lang)
            _binding(_name(name),lang)
            _need(name==unit.bindings.declaration(name) and name not in env,_SHAPE)
            value = _operand(q,expr,unit,env)
            _type(hint,type(value) is int,lang)
            env[name] = value
        elif not writer_call(q,unit,node):
            obj,method,args = local._member(node,lang)
            _need(method==(b"push" if lang in _ECMA else b"append") and len(args)==1,_SHAPE)
            dest = _operand(q,obj,unit,env)
            terms = _operand(q,args[0],unit,env)
            _need(type(dest) is int and type(terms) is tuple,_SHAPE)
            writes.append(_Append(dest,terms,((proc,node),)))
        else:
            inner = _target(q,unit,node)
            bindings = tuple(_operand(q,n,unit,env) for n in inner.arguments)
            nested = _summary(q,inner,bindings,active+(proc,))
            for effect in _apply(q,nested,bindings):
                writes.append(_Append(effect.dest,effect.terms,((proc,node),)+effect.path))
        _limit(len(writes)<=local._TERMS)
    _need(writes,_SHAPE)
    _limit(len(q.text_writers)<32)
    q.text_writers[key] = tuple(writes)
    return q.text_writers[key]


def _first_summary(q,target,actual):
    """Reuse a complete entry plan within a single immutable caller service.

    The direct call, module boundary and actual operands are already checked
    for this occurrence. A nested encounter must observe its own active stack,
    signature ledger and previous summaries, so delegate it to normal analysis.
    """
    if getattr(q,"text_links",None) or q.text_writers or len(q.signatures)!=1 or q.unit.node not in q.signatures:
        return _summary(q,target,actual)
    key = target.unit,tuple(type(x) is int for x in actual)
    cache = q.callers._writer_plans
    tag = q.file,key
    if cache is not None and tag in cache:
        charge,signatures,entries = cache[tag]
        if (q.unit.node not in signatures and len(signatures)<q.limits.functions
                and charge<=q.work):
            q.spend(charge)
            q.signatures.update(signatures)
            q.text_writers.update(entries)
            cache.move_to_end(tag)
            return entries[key]
    before = q.work
    result = _summary(q,target,actual)
    # Bound retained syntax independently of the per-query limit. No caller
    # actuals, answers, environments or instantiated writes enter the plan.
    weight = sum(1+len(w.terms)+len(w.path) for values in q.text_writers.values() for w in values)
    if weight<=512:
        if cache is None:
            from collections import OrderedDict
            cache = q.callers._writer_plans = OrderedDict()
        signatures = {fn:params for fn,params in q.signatures.items() if fn!=q.unit.node}
        cache[tag] = before-q.work,signatures,q.text_writers.copy()
        if len(cache)>4:
            cache.popitem(last=False)
    return result


def apply(prefix, stmt, node):
    q = prefix.q
    _need(prefix.lang in _ECMA|{"java","python"},_SHAPE)
    target = _target(q,prefix.unit,node)
    actual = []
    for arg in target.arguments:
        obj = prefix.current(arg) if arg.type=="identifier" else None
        if obj is None:
            prefix.scalar(arg)
        actual.append(obj if obj is not None else (arg,))
    if not hasattr(q,"text_writers"):
        q.text_writers = {}
    summary = _first_summary(q,target,actual)
    for write in _apply(q,summary,actual):
        _limit(len(prefix.history)<local._STATEMENTS)
        if q.writer_literals is not None:
            # Zero denotes an actual in this call. Positive numbers address
            # the ordered helper path and only permit literal source leaves.
            owners = {proc:i+1 for i,(proc,_) in enumerate(write.path)}
            _need(all(n not in q.writer_literals or q.writer_literals[n] in owners for n in write.terms),_SHAPE)
            prefix.term_owners[len(prefix.history)] = [
                owners[q.writer_literals[n]] if n in q.writer_literals else 0 for n in write.terms]
        prefix.paths[len(prefix.history)] = write.path
        prefix.record(stmt,"writer",write.dest,write.terms)


def attach(prefix,row,end):
    from .shape_schema import digest
    events = row["storageEvents"]
    depth = 0
    for i,path in prefix.paths.items():
        if i<end:
            depth = max(depth,len(path))
            snapshot = prefix.q.writer_literals is not None
            if snapshot:
                events[i]["termOwners"] = list(prefix.term_owners[i])
            steps = []
            for proc,call in path:
                file = prefix.q.text_links.index.files[proc] if snapshot else prefix.q.file
                steps.append(dict(target=_at(file,proc),operation=_at(file,call)))
            events[i]["path"] = steps
    row["storageTag"] = digest([row["identity"],row["site"],events])
    if getattr(prefix.q,"helper_heights",None) is not None:
        prefix.q.helper_heights[row["id"]] = depth


def extra_sites(row):
    return 2*sum(len(event.get("path",())) for event in row.get("storageEvents",()))


def context(fact,info):
    """Expose bounded writer locations without copying input text or literal values."""
    from .range_links import path
    items = [n for n in fact["nodes"] if n.get("kind")=="text-join"]
    info.update(storage="accumulators",textAssemblies=len(items))
    if "writes" not in fact:
        return
    events = [event for n in items for event in n.get("storageEvents",[]) if event.get("action")=="writer"]
    info.update(writes=fact["writes"],writerEvents=len(events))
    if fact["writes"]=="snapshot":
        seen = {}
        for event in events:
            caller = event["site"]
            for step in event["path"]:
                target,origin = step["target"],step["operation"]
                key = (caller["file"],caller["byteOffset"]["start"],target["file"],
                       target["byteOffset"]["start"],origin["byteOffset"]["start"])
                seen[key] = dict(sourceFile=path(caller["file"]),line=caller["line"],
                                 targetFile=path(target["file"]),targetLine=target["line"],
                                 operationLine=origin["line"])
                caller = origin
        info.update(writerSites=list(seen.values())[:8],omittedWriterSites=max(0,len(seen)-8))
