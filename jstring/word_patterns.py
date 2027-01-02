"""Resolve a fixed pattern at the read that supplied a text comparison.

Keep source ranges and lengths in the receipt. No pattern text is emitted.
"""
from .arguments import _at
from .decision_errors import Exhausted, Unsupported
from .handle_guards import _unwrap
from .predicates import parts


_LITERALS = {"string","string_literal","interpreted_string_literal"}


def _need(ok):
    if not ok:
        raise Unsupported("expected a fixed local text pattern at this read")


def _definitions(paths,read,used):
    from .argument_language import _slot
    unit = paths.unit
    slot = unit.bindings.declaration(read)
    _slot(slot,unit.lang)
    frame = getattr(paths,"frame",None)
    if frame is not None:
        _need(frame.definitions and slot in frame.definitions)
        used.add((frame.call,slot))
        return [(slot,frame.definitions[slot])]
    plan = unit.data_slice
    if plan.exhausted:
        raise Exhausted("local pattern slice limit exceeded")
    sites = plan.index.get(read,())
    _need(not plan.reasons and len(sites)==1)
    reaching = plan.reaching
    use = reaching.uses[sites[0]]
    defs = use["definitions"]
    _need(not use["mayBeUnassigned"] and defs and len(defs)<=8)
    result = []
    for d in defs:
        _need(reaching.defs[d]["kind"]=="assignment" and d in plan.rhs)
        write = reaching.def_nodes[d]
        if unit.lang=="python" and write!=slot:
            _slot(write,unit.lang)
        result.append((write,plan.rhs[d]))
    return result


def _resolve(paths,root):
    from .word_conditions import _literal
    used = set()
    remaining = 32

    def visit(node,depth):
        nonlocal remaining
        remaining -= 1
        paths.query.spend()
        if remaining<0 or depth>12:
            raise Exhausted("named text pattern expansion limit exceeded")
        node = _unwrap(node)
        site = _at(paths.file,node)
        if node.type in _LITERALS:
            value = _literal(node,True)
            return value,dict(site=site,size=len(value))
        if node.type=="identifier":
            copies = []
            value = None
            for write,expr in _definitions(paths,node,used):
                _need(write.end_byte<=expr.start_byte and expr.end_byte<=node.start_byte)
                word,item = visit(expr,depth+1)
                _need(value is None or word==value)
                value = word
                copies.append(dict(write=_at(paths.file,write),value=item))
            return value,dict(site=site,copies=copies)
        _need(node.type in ("binary_operator","binary_expression"))
        p = parts(node)
        _need(len(p)==3 and p[1].type=="+")
        a,left = visit(p[0],depth+1)
        b,right = visit(p[2],depth+1)
        if len(a)+len(b)>16:
            raise Exhausted("text predicate length limit exceeded")
        return a+b,dict(site=site,parts=[left,right])

    value,proof = visit(root,0)
    return value,proof,used


def atom(paths,node,op,ident,pattern):
    """For equality either operand can be the fixed side."""
    from .word_conditions import _literal
    pairs = [(ident,pattern)]
    if op=="eq":
        pairs.append((pattern,ident))
        pairs.sort(key=lambda pair:pair[1].type not in _LITERALS)
    for operand,fixed in pairs:
        if fixed.type in _LITERALS:
            value = _literal(fixed,paths.joint and op=="eq")
            return paths.record(node,op,operand,value,len(value))
        try:
            value,proof,used = _resolve(paths,fixed)
        except Unsupported:
            continue
        _need(value or paths.joint and op=="eq")
        mask = paths.record(node,op,operand,value,len(value))
        paths.tests[-1]["pattern"] = proof
        if used:
            paths.query.locals_pending.difference_update(used)
        return mask
    raise Unsupported("neither comparison operand was a fixed local text pattern")


def verify(test,owner,source):
    """Validate source order, copy fan-in and lengths at the original decision."""
    from .word_branches import _inside
    from .review_inputs import _member, _site
    remaining = 32

    def before(a,b):
        return a["byteOffset"]["end"]<=b["byteOffset"]["start"]

    def visit(item,outer,depth):
        nonlocal remaining
        remaining -= 1
        _need(depth<=12 and remaining>=0 and type(item) is dict)
        site = item["site"]
        _need(_inside(outer,site) and _member(owner,site))
        if item.keys()=={"site","size"}:
            n = item["size"]
            _need(type(n) is int and 0<=n<=16)
            return n
        if item.keys()=={"site","parts"}:
            pair = item["parts"]
            _need(type(pair) is list and len(pair)==2)
            n = sum(visit(p,site,depth+1) for p in pair)
            _need(before(pair[0]["site"],pair[1]["site"]))
            return n
        _need(item.keys()=={"site","copies"})
        copies = item["copies"]
        _need(type(copies) is list and 1<=len(copies)<=8)
        values,writes = set(),set()
        for part in copies:
            _need(type(part) is dict and part.keys()=={"write","value"})
            where,child = part["write"],part["value"]
            _need(_site(where) and _member(owner,where))
            values.add(visit(child,owner,depth+1))
            _need(before(where,child["site"]) and before(child["site"],site))
            writes.add(where["byteOffset"]["start"])
        _need(len(values)==1 and len(writes)==len(copies))
        return values.pop()

    root = test["pattern"]
    _need(test["op"] in ("eq","starts","contains","ends") and _site(owner)
          and _site(test["site"]) and _site(source) and visit(root,test["site"],0)==test["size"]
          and "size" not in root and (before(root["site"],source) or before(source,root["site"])))


def writes(root):
    pending = [root]
    while pending:
        item = pending.pop()
        pending.extend(item.get("parts",()))
        for branch in item.get("copies",()):
            yield branch["write"]
            pending.append(branch["value"])
