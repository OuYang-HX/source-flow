"""Backslice the acyclic control prefix of a Boolean operand or standalone call."""
from itertools import islice

from . import boolean_expression as syntax
from .arguments import _at
from .boolean_contract import _read, _public
from .boolean_domain import _evaluate
from .decision_errors import Exhausted
from .control_prefix import prefix
from .local_flags import _assignment, _binding
from .range_program import need
from .result_events import group
from .sql_predicate import _Truth

NOTE = "acyclic Boolean prefix, direct scalar assignments, precise input rows at each join"


def _slots(flow,file,unit):
    fn,lang = unit.node,unit.lang
    syntax._context(flow,file,fn,lang)
    params = tuple(islice(syntax._parameters(flow,file,fn,lang,True),17))
    ir = unit.ir
    if ir.exhausted or len(ir.slots)>16 or len(ir.blocks)>256:
        raise Exhausted("Boolean prefix budget exceeded")
    need(params and set(params)==set(ir.params) and ir.graph is unit.cfg and not ir.reasons,
         "expected ordinary Boolean parameters and local bindings")
    locals_ = tuple(sorted((s for s in ir.slots if s not in params),key=lambda n:n.start_byte))
    slots = params+locals_
    need(all(s.text.isascii() for s in slots),"expected ordinary Boolean names")
    syntax._validate_names(tuple(s.text.decode("ascii") for s in slots),lang)
    return params,slots


def _formula(flow,file,unit,value,slots):
    tree,_,reads = syntax.parse_condition(flow,file,unit.lang,value,slots)
    need(all(unit.ir.bindings.declaration(node)==slots[k] for k,node in reads),"uncertain Boolean read")
    return dict(test=_public(tree),reads=[dict(index=i,**_at(file,n)) for i,n in reads],site=_at(file,value))


def capture(flow,file,node,unit):
    params,slots = _slots(flow,file,unit)
    root,order = prefix(unit,node)
    ir = unit.ir
    index = {b:i for i,b in enumerate(order)}
    mutable = set()
    program = []
    for b in order:
        code,owner = ir.code[b],ir.nodes[b]
        if b==order[-1]:
            break
        kind = ir.blocks[b]["kind"]
        edges = {label:index.get(dst) for dst,label in ir.succ[b]}
        if kind=="branch":
            need(len(code)==1 and code[0].action.kind=="test" and edges.keys()=={"true","false"})
            stmt = _formula(flow,file,unit,group(code[0].action.value),slots)
            program.append(dict(kind="test",yes=edges["true"],no=edges["false"],**stmt))
            continue
        need(kind in ("entry","statement") and edges.keys()=={"next"} and edges["next"] is not None,
             "unsupported control before observation")
        if not code:
            program.append(dict(kind="pass",next=edges["next"]))
            continue
        need(len(code)==1 and code[0].action.kind=="bind" and code[0].action.value is not None
             and not code[0].conditional,"expected a single Boolean assignment before the observation")
        ins,slot = code[0],code[0].slot
        need(slot in slots and slot not in params,"expected a local Boolean write")
        binding = _binding(unit.lang,owner)
        if binding:
            name,value,can_write = binding
            need(slot==name,"unconfirmed Boolean declaration")
            if can_write:
                mutable.add(slot)
        else:
            assignment = _assignment(unit.lang,owner)
            need(assignment,"expected a simple Boolean assignment")
            name,value = assignment
            need(unit.lang=="python" or slot in mutable,"ambiguous local mutation")
        need(ins.action.target==name and ir.bindings.declaration(name)==slot,"uncertain Boolean target")
        program.append(dict(kind="set",slot=slots.index(slot),target=_at(file,name),next=edges["next"],
                            **_formula(flow,file,unit,value,slots)))
    return root,params,slots,dict(locals=[_at(file,s) for s in slots[len(params):]],prefix=program)


def _value(row,columns,defined,active,full,path):
    from .review_inputs import _site
    test,used = _read(row["test"],False)
    uses,site = row["reads"],row["site"]
    need(_site(site) and site["file"]==path and type(uses) is list and len(uses)==len(used))
    end = site["byteOffset"]["start"]
    for i,p in zip(used,uses,strict=True):
        need(_site(p) and p["file"]==path and type(p["index"]) is int and p["index"]==i
             and end<=p["byteOffset"]["start"]<p["byteOffset"]["end"]<=site["byteOffset"]["end"]
             and i<len(columns) and not active & ~defined[i],"read of a missing Boolean value")
        end = p["byteOffset"]["end"]
    return _evaluate(test,columns,full).yes & active


def arrive(f,inputs,full):
    from .review_inputs import _site
    local,program = f["locals"],f["prefix"]
    path = f["site"]["file"]
    count = len(inputs)
    need(type(local) is list and count+len(local)<=16 and type(program) is list and 1<=len(program)<=255)
    need(all(_site(p) and p["file"]==path for p in local))
    # Every input follows exactly one edge. Writes update only that subset
    # of the store. At a join the incoming masks are necessarily disjoint.
    columns = list(inputs)+[_Truth(0,full)]*len(local)
    defined = [full]*count+[0]*len(local)
    active,seen = [full]+[0]*len(program),{0}
    for i,row in enumerate(program):
        def send(dest,mask):
            if dest is not None:
                need(type(dest) is int and i<dest<len(active) and not active[dest]&mask,"invalid Boolean edge")
                active[dest] |= mask
                seen.add(dest)
        need(i in seen and type(row) is dict,"unconnected Boolean prefix")
        here = active[i]
        if row["kind"]=="test":
            yes = _value(row,columns,defined,here,full,path)
            need(row["yes"] is not None or row["no"] is not None)
            send(row["yes"],yes)
            send(row["no"],here^yes)
        else:
            need(row["kind"] in ("set","pass") and row["next"] is not None)
            if row["kind"]=="set":
                k,p = row["slot"],row["target"]
                need(type(k) is int and count<=k<len(columns) and _site(p) and p["file"]==path
                     and p["byteOffset"]["start"]>=local[k-count]["byteOffset"]["start"])
                yes = _value(row,columns,defined,here,full,path)
                now = (columns[k].yes & ~here)|yes
                columns[k] = _Truth(now,full^now)
                defined[k] |= here
            send(row["next"],here)
    need(len(program) in seen,"missing Boolean observation")
    return columns,defined,active[-1]
