"""Locate conditional expressions only on local paths to the selected operands."""
from collections import defaultdict

from .arguments import _at
from .decision_errors import Exhausted, Unsupported
from .predicates import parts


def _condition(node,lang):
    items = parts(node)
    if lang=="python":
        if len(items)==5 and items[1].type=="if" and items[3].type=="else":
            return items[2]
    elif len(items)==5 and items[1].type=="?" and items[3].type==":":
        return items[0]
    raise Unsupported("expected an ordinary conditional expression")


def relevant(query,unit,roots,order):
    """Follow assignments back from the observation and the preceding tests."""
    ir,source = unit.ir,unit.data_slice
    if source.exhausted:
        raise Exhausted("local decision slice limit exceeded")
    if source.reasons:
        raise Unsupported("unconfirmed local decision slice")
    pending = [(order[-1],root) for root in roots]
    for b in order[:-1]:
        if ir.blocks[b]["kind"]=="branch":
            pending.extend((b,c.action.value) for c in ir.code[b] if c.action.kind=="test")
    result,visited = defaultdict(list),set()
    while pending:
        b,node = pending.pop()
        if node in visited:
            continue
        query.spend()
        visited.add(node)
        if node.type=="identifier":
            for index in source.index.get(node,()):
                for d in source.reaching.uses[index]["definitions"]:
                    query.spend()
                    if d in source.rhs:
                        pending.append((source.reaching.defs[d]["block"],source.rhs[d]))
        if node.type in ("ternary_expression","conditional_expression"):
            result[b].append(node)
        pending.extend((b,child) for child in node.named_children if not child.is_extra)
    return result


def add(branch,paths,exprs,pc):
    for node in sorted(exprs,key=lambda p:(p.start_byte,-p.end_byte)):
        condition = _condition(node,paths.unit.lang)
        start = len(paths.tests)
        decision = dict(at=pc,site=_at(paths.file,condition),test=paths.test(condition),
                        count=len(paths.tests)-start)
        branch.inline[node] = decision


def verify(item,step,nodes,inside,*,frame=None):
    k = item.get("node")
    if type(k) is not int or not 0<=k<len(nodes):
        raise Unsupported("unbound conditional expression")
    node = nodes[k]
    if (node["kind"]!="alternatives" or node.get("frame")!=frame or len(node["edges"])!=2
            or not inside(step["site"],node["site"]) or not inside(node["site"],item["site"])):
        raise Unsupported("misplaced conditional expression")
    pieces = [item["site"]]
    form = item.get("form")
    if form is not None and (frame is None or form not in ("if","early")):
        raise Unsupported("unexpected conditional return form")
    for j,edge in enumerate(node["edges"]):
        arm = nodes[edge["to"]]["site"]
        if j==1 and form=="early":
            if not inside(step["site"],arm) or node["site"]["byteOffset"]["end"]>arm["byteOffset"]["start"]:
                raise Unsupported("misplaced fallback return")
        elif not inside(node["site"],arm):
            raise Unsupported("misplaced conditional operand")
        pieces.append(arm)
    if form and not all(a["byteOffset"]["end"]<=b["byteOffset"]["start"] for a,b in zip(pieces,pieces[1:])):
        raise Unsupported("unexpected return order")
    spans = sorted((piece["byteOffset"]["start"],piece["byteOffset"]["end"]) for piece in pieces)
    if spans[0][1]>spans[1][0] or spans[1][1]>spans[2][0]:
        raise Unsupported("overlapping conditional operands")
    return k
