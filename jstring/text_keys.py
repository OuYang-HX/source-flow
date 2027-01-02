"""Correlate positional text values on the same Boolean execution.

Only a partition of the selected positions leaves this module. No source
characters or literal equality across separate rows are needed for the answer.
"""
from .arguments import _at
from .guards import _MAX_EVIDENCE, _strip
from .decision_errors import Unsupported
from .text_choices import _domain, _prefix, _row_ids


NOTES = [
    "all primitive Boolean input vectors, parameter zero is the low bit",
    "ordinary immutable text arguments, no conversions, normalization or hidden writes",
    "compare exact Unicode text within each reached call, each row counts at most once",
    "ordinary direct names, no macros, substitutions, dynamic dispatch or loading effects"]


def need(condition,reason="incomplete text tuple evidence"):
    if not condition:
        raise Unsupported(reason)


def _native(flow,file,node,unit,args):
    from .native_text_plan import plan
    from .native_text_values import evaluate
    params,bindings = plan(flow.ev.root_of(file),unit.node,node,unit.lang,arguments=args)
    cols,notes,_ = evaluate(unit.lang,params,bindings,node,common_literals=True,arguments=args)
    if unit.lang in ("c","cpp"):
        need(all("\x00" not in text for col in cols for text in col),"embedded text terminator")
    return params,cols,[dict(role=role,**_at(file,item)) for role,item in notes]


def _columns(flow,file,node,unit,args):
    from .return_text import _Returns
    first = _strip(args[0])
    if unit.lang=="go" and unit.bindings.issues:
        from .go_parallel import prepare
        unit = prepare(unit)
    params = _domain(flow,file,first,unit,expressions=True,composed=True,observe_argument=True,
                     allow_exit=True,transforms=True,common_literals=True,argument_count=len(args))
    paths = _Returns(file,unit,flow,local_helpers=True,transforms=True)
    paths.common_literals = True
    if unit.lang=="go":
        from .go_composed import prepare_entry
        prepare_entry(paths,first)
    universe,initial = paths.signature()
    ir = paths.ir
    places = [(i,j) for i,code in enumerate(ir.code) for j,ins in enumerate(code)
              if _prefix(ins,node,ir,True)==()]
    need(len(places)==1,"expected a complete call at the observation")
    block,index = places[0]
    cols = [{} for _ in args]
    seen = 0
    for active,env in paths.arrivals(block,universe,initial):
        need(not active & seen)
        seen |= active
        if env is None:
            continue
        for ins in ir.code[block][:index]:
            paths.spend()
            paths.store(ins,env,active)
        for arg,values in zip(args,cols,strict=True):
            arrived = 0
            for (sort,text),bits in paths.evaluate(arg,env,active).items():
                need(sort is str and not arrived & bits,"expected pure text arguments")
                arrived |= bits
                values[text] = values.get(text,0) | bits
            need(arrived==active,"missing text value")
    need(seen==universe)
    return params,cols,list(paths.proof.values())


def lower(flow,file,node,unit,policy):
    from .range_targets import qualified
    from .handle_syntax import call
    extra = {}
    if "receiver" in policy:
        need(unit.lang not in ("c","cpp","go","rust"),"unsupported qualified text receiver")
        _,args,extra["receiverSite"] = qualified(node,unit.lang,unit.node)
    else:
        name,args = call(node,unit.lang)
        if unit.lang not in ("java","c","cpp","rust"):
            need(all(slot.text!=name for slot in unit.ir.slots),"ambiguous destination")
    need(len(args)==policy["arity"],"unexpected text tuple width")
    collect = _native if unit.lang in ("c","cpp","rust") else _columns
    params,cols,notes = collect(flow,file,node,unit,args)
    width = 1 << len(params)
    # Each column partitions exactly the same set of arrivals. A separate
    # equality map per row avoids correlating unrelated input alternatives.
    matrices = [[None]*width for _ in args]
    for values,matrix in zip(cols,matrices,strict=True):
        for text,bits in values.items():
            for r in _row_ids(bits):
                need(r<width and matrix[r] is None)
                matrix[r] = text
    rows = []
    for r in range(width):
        values = [col[r] for col in matrices]
        if None in values:
            need(all(v is None for v in values),"inconsistent argument arrivals")
            rows.append(None)
        else:
            classes = {}
            rows.append([classes.setdefault(values[i],len(classes)) for i in policy["positions"]])
    return dict(owner=_at(file,unit.node),parameters=[_at(file,p) for p in params],
                arguments=[_at(file,a) for a in args],evidence=notes,classes=rows,**extra)


def verify(ev,site,file,policy,lang):
    from .argument_sources import _LANGUAGES
    from .range_targets import verify as receiver
    from .review_inputs import _member,_site
    owner = ev["owner"]
    need(lang in _LANGUAGES and _site(owner) and _member(owner,dict(site,file=file)))
    receiver(ev,site,file,policy,lang)
    params,args,notes = ev["parameters"],ev["arguments"],ev["evidence"]
    need(type(params) is list and len(params)<=8 and type(args) is list and len(args)==policy["arity"]
         and type(notes) is list and len(notes)<=max(95,_MAX_EVIDENCE))
    for seq,base in ((params,owner),(args,dict(site,file=file))):
        end = base["byteOffset"]["start"]
        for item in seq:
            need(_member(base,item) and end<=item["byteOffset"]["start"])
            end = item["byteOffset"]["end"]
        if seq is params:
            need(end<=site["byteOffset"]["start"])
    need(all(_site(p) and p["file"]==file and type(p["role"]) is str for p in notes))


def visit_rows(policy,ev,visit):
    size = len(ev["parameters"])
    rows = ev["classes"]
    selected = policy["positions"]
    need(type(rows) is list and len(rows)==1<<size)
    reached = 0
    for n,row in enumerate(rows):
        if row is None:
            continue
        need(type(row) is list and len(row)==len(selected))
        used = 0
        for v in row:
            need(type(v) is int and 0<=v<=used)
            used += int(v==used)
        reached += 1
        visit(None,[bool(n & (1<<i)) for i in range(size)],dict(zip(selected,row,strict=True)),None)
    need(reached,"no Boolean input reaches this observation")
    return dict(total=len(rows),reached=reached,notReached=len(rows)-reached)
