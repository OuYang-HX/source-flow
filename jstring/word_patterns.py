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
    selected = False

    def check(words):
        if len(words)>4 or any(len(word)>16 for word in words):
            raise Exhausted("local text pattern set limit exceeded")
        return words

    def visit(node,depth):
        nonlocal remaining,selected
        remaining -= 1
        paths.query.spend()
        if remaining<0 or depth>12:
            raise Exhausted("named text pattern expansion limit exceeded")
        node = _unwrap(node)
        site = _at(paths.file,node)
        from .word_templates import candidate,expand,FRAGMENTS
        if candidate(node,paths.unit.lang):
            selected = True
            values = {""}
            for child,_ in expand(node,{},paths.unit.lang,paths.file):
                extra = {child.text.decode()} if child.type in FRAGMENTS else visit(child,depth+1)[0]
                values = check({a+b for a in values for b in extra})
            return values,None
        if node.type in _LITERALS:
            value = _literal(node,True)
            return {value},dict(site=site,size=len(value))
        if node.type=="identifier":
            copies = []
            values = set()
            for write,expr in _definitions(paths,node,used):
                _need(write.end_byte<=expr.start_byte and expr.end_byte<=node.start_byte)
                words,item = visit(expr,depth+1)
                values.update(words)
                check(values)
                copies.append(dict(write=_at(paths.file,write),value=item))
            return values,dict(site=site,copies=copies)
        if node.type in ("conditional_expression","ternary_expression"):
            from .word_alternatives import _condition
            _condition(node,paths.unit.lang)
            p = parts(node)
            left,right = (p[0],p[4]) if paths.unit.lang=="python" else (p[2],p[4])
            # The graph will bind the selected arm at this expression, even
            # when folding happens to give both alternatives the same value.
            selected = True
            return check(visit(left,depth+1)[0] | visit(right,depth+1)[0]),None
        _need(node.type in ("binary_operator","binary_expression"))
        p = parts(node)
        _need(len(p)==3 and p[1].type=="+")
        a,left = visit(p[0],depth+1)
        b,right = visit(p[2],depth+1)
        words = check({x+y for x in a for y in b})
        return words,dict(site=site,parts=[left,right])

    values,proof = visit(root,0)
    return sorted(values),None if selected or len(values)>1 else proof,used


def atom(paths,node,op,ident,pattern):
    """For equality either operand can be the fixed side."""
    from .word_conditions import _literal
    from .word_templates import candidate
    def direct(value):
        return value.type in _LITERALS and not candidate(value,paths.unit.lang)
    pairs = [(ident,pattern)]
    if op=="eq":
        pairs.append((pattern,ident))
        pairs.sort(key=lambda pair:not direct(pair[1]))
    for operand,fixed in pairs:
        if direct(fixed):
            value = _literal(fixed,paths.joint and op=="eq")
            return paths.record(node,op,operand,value,len(value))
        try:
            words,proof,used = _resolve(paths,fixed)
        except Unsupported:
            continue
        _need("" not in words or paths.joint and op=="eq")
        if proof is None:
            from .word_lookups import record
            return record(paths,node,op,operand,fixed,words)
        value, = words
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
