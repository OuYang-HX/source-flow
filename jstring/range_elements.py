"""Resolve a selected zero-based subscript against local sequence bindings."""
from . import sequence_cells as cells, sequence_managed as managed, sequence_native as native
from .decision_errors import Unsupported
from .model import children
from .range_program import limit, need
from .sequence_helpers import subscript
from .sequence_state import _NATIVE
from .structure import position


def _bindings(lower,base):
    """Follow the selected binding only. No intervening array effects are dropped."""
    key = base.text
    chain = []
    names = set()
    for row in reversed(lower.rows):
        if row.end_byte>lower.target.start_byte:
            continue
        try:
            op = (native.statement(lower.lang,row,set()) if lower.lang in _NATIVE
                  else managed._statement(lower.lang,row))
        except Unsupported:
            continue
        if op[0] not in ("new","bind") or op[2].text!=key:
            continue
        need(key not in names and key not in lower.ids,"ambiguous sequence binding")
        names.add(key)
        chain.append(op)
        limit(len(chain)<=16)
        if op[0]=="new":
            break
        key = op[3].text
    need(chain and chain[-1][0]=="new","missing a local sequence allocation")
    chain.reverse()
    rows = {op[1] for op in chain}
    lower.rows = [row for row in lower.rows if row not in rows]
    # The numeric program may not read, rebind or mutate the sequence.
    pending = list(lower.rows)
    while pending:
        part = pending.pop()
        if part.start_byte>=lower.target.end_byte:
            continue
        if part.type=="identifier" and part.text in names:
            need(part==base,"unconfirmed access to a sequence binding")
        pending.extend(children(part))
    return chain


def bind(lower,node,execution):
    lang = lower.lang
    base,index = subscript(lang,node)
    cast = False
    if lang=="rust" and index.type!="integer_literal":
        need(index.type=="type_cast_expression","expected an explicit Rust index conversion")
        index,_,target = managed._shape(index,"*","as","primitive_type")
        need(target.text==b"usize","expected a usize index")
        cast = True
    chain = _bindings(lower,base)
    value = cells.run(lang,(*chain,("observe",node,base,(("array",base),))))
    extent = len(value.initial)
    lower.operands[node] = index
    info = dict(extent=extent,declaration=position(chain[0][1]),
                bindingSites=[position(op[2]) for op in chain],
                initializers=[position(v) for v in chain[0][5]],
                indexSite=position(index),baseSite=position(base),beforeUsize=cast)
    return dict(execution,minAllowed=0,maxAllowed=extent-1),info


def verify(f,path,lang,execution):
    from .review_observations import _point
    size,init,chain = f["extent"],f["initializers"],f["bindingSites"]
    need(type(size) is int and 1<=size<=64 and type(init) is list and len(init)==size)
    need(type(chain) is list and 1<=len(chain)<=16 and _point(f["declaration"],path))
    need(type(f["beforeUsize"]) is bool and (not f["beforeUsize"] or lang=="rust"))
    anchor = f["statementSite"] if "context" in f else f["callSite"]
    decl = f["declaration"]["byteOffset"]
    site = f["site"]["byteOffset"]
    need(decl["end"]<=anchor["byteOffset"]["start"])
    cursor = decl["start"]
    for p in [chain[0],*init]:
        need(_point(p,path) and cursor<=p["byteOffset"]["start"] and p["byteOffset"]["end"]<=decl["end"])
        cursor = p["byteOffset"]["end"]
    cursor = decl["end"]
    for p in chain[1:]:
        need(_point(p,path) and cursor<=p["byteOffset"]["start"])
        cursor = p["byteOffset"]["end"]
    need(cursor<=anchor["byteOffset"]["start"])
    base,operand = f["baseSite"],f["indexSite"]
    need(_point(base,path) and _point(operand,path) and base["byteOffset"]["start"]==site["start"]
         and base["byteOffset"]["end"]<operand["byteOffset"]["start"]
         and operand["byteOffset"]["end"]<site["end"])
    return dict(execution,minAllowed=0,maxAllowed=size-1)
