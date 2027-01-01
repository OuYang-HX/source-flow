"""Compile an acyclic Boolean store to the event solver's ordinary edge masks.

Each input row follows one path, so disjoint branches can update disjoint
bits of a single store. No Cartesian product of local values is needed.
"""
from .decision_errors import Exhausted
from .guarded_events import _ECMA, _TYPES, _atomic, _check, _condition, _name
from .model import children
from .predicates import parts


_SHAPE = "expected a simple initialized Boolean local or plain assignment"
_WRITE = "ambiguous, immutable or uninitialized Boolean local"
_GRAPH = "Boolean locals require acyclic statement control"


def _one(node):
    items = children(node)
    _check(len(items)==1, _SHAPE)
    return items[0]


def _field(node, key):
    part = node.child_by_field_name(key)
    _check(part is not None, _SHAPE)
    return part


def _binding(lang, stmt):
    """Return identifier, expression and mutability for an initialized declaration."""
    if lang in _ECMA and stmt.type=="lexical_declaration":
        item = _one(stmt)
        first = parts(stmt)[0].type
        _check(first in {"let","const"} and item.type=="variable_declarator",_SHAPE)
        name, value = _field(item,"name"), _field(item,"value")
        hint = item.child_by_field_name("type")
        _check(not hint or lang!="javascript" and _one(hint).text==b"boolean",_SHAPE)
        _check(children(item)==[name]+([hint] if hint else [])+[value],_SHAPE)
        return name,value,first=="let"
    if lang in {"java","c","cpp"} and stmt.type in {"local_variable_declaration","declaration"}:
        hint, item = _field(stmt,"type"), _field(stmt,"declarator")
        _check(hint.text==_TYPES[lang] and children(stmt)==[hint,item]
               and item.type in {"variable_declarator","init_declarator"},_SHAPE)
        name = _field(item,"name" if lang=="java" else "declarator")
        value = _field(item,"value")
        _check(children(item)==[name,value],_SHAPE)
        return name,value,True
    if lang=="rust" and stmt.type=="let_declaration":
        name,value = _field(stmt,"pattern"),_field(stmt,"value")
        hint = stmt.child_by_field_name("type")
        nodes = children(stmt)
        mutable = nodes[0].type=="mutable_specifier"
        _check(not hint or hint.type=="primitive_type" and hint.text==b"bool",_SHAPE)
        _check(nodes[int(mutable):]==[name]+([hint] if hint else [])+[value],_SHAPE)
        return name,value,mutable
    if lang=="go" and stmt.type=="short_var_declaration":
        return _one(_field(stmt,"left")), _one(_field(stmt,"right")), True
    return None


def _assignment(lang, owner):
    if lang=="go" and owner.type=="assignment_statement":
        expr = owner
    elif owner.type=="expression_statement":
        expr = _one(owner)
        if expr.type not in {"assignment_expression","assignment"}:
            return None
    else:
        return None
    left, right = _field(expr,"left"), _field(expr,"right")
    tokens = parts(expr)
    _check(len(tokens)==3 and tokens[0]==left and tokens[1].type=="=" and tokens[2]==right,_SHAPE)
    return (_one(left),_one(right)) if lang=="go" else (left,right)


def _steps(unit, graph, edges):
    owners = unit.cfg.block_nodes()
    counts = [0]*len(edges)
    for outgoing in edges:
        for dst,_ in outgoing:
            counts[dst] += 1
    _check(counts[0]==0 and len(owners)==len(edges),_GRAPH)
    order = [n for n,count in enumerate(counts) if not count]
    for index in order:
        for dst,_ in edges[index]:
            counts[dst] -= 1
            if counts[dst]==0:
                order.append(dst)
    _check(len(order)==len(edges),_GRAPH)
    for index in order:
        yield index, owners[index], graph["blocks"][index]["kind"], edges[index]


def _marker(unit, owner, active, names, function, evaluate, positional):
    expr = _one(owner)
    _check(expr.type in {"call","method_invocation","call_expression"}, _SHAPE)
    fn = expr.child_by_field_name("name") or expr.child_by_field_name("function")
    args = _field(expr,"arguments")
    name = _name(fn)
    _check(name not in names and (name!=function or positional=="recursive")
           and unit.bindings.declaration(fn) is None
           and children(expr)==[fn,args], "ambiguous marker call")
    values = children(args)
    if positional:
        from .direct_calls import arguments
        _check(len(values)<=6 and tuple(values)==arguments(expr,unit.lang),
               "expected at most six positional Boolean arguments")
        if len(values)>1:
            return expr, name.decode("ascii"), active, tuple(evaluate(v,active) for v in values)
    _check(len(values)<=1, "expected a marker with at most one Boolean argument")
    return expr, name.decode("ascii"), active, evaluate(values[0],active) if values else None


def compile_rows(unit, graph, edges, masks, full, function, *, markers=None, positional_calls=False):
    """Validate every statement and compute a definite definition mask per local."""
    lang = unit.lang
    formals = set(masks)
    names = {_name(key) for key in formals}
    declared = {key for key,*_ in unit.bindings.locals_in_order()} - formals
    names.update(_name(key) for key in declared)
    # The event binder has already capped this function at 2048 syntax
    # nodes and 256 control blocks. Each statement scans at most 38 slots.
    _check(len(declared)<=32,"Boolean local limit exceeded")
    _check(len(names)==len(formals)+len(declared),"shadowed Boolean local")
    _check(lang not in _ECMA or not names & {b"arguments",b"eval"},_SHAPE)
    mutable = set()
    defined = {slot:full for slot in masks}
    live = [full]+[0]*(len(edges)-1)
    calls = False

    def evaluate(expr, active):
        # A value is usable only if all rows that read it assigned it.
        values = {k:masks[k]&active for k,rows in defined.items() if rows&active==active}
        return _condition(expr,unit,values,active)

    for idx,owner,kind,out in _steps(unit,graph,edges):
        active = live[idx]
        if kind=="branch":
            _check(len(out)==2 and {label for _,label in out}=={"true","false"},_GRAPH)
            yes = evaluate(owner,active)
            out[:] = [(dst,yes if label=="true" else active^yes) for dst,label in out]
        elif kind=="exit":
            _check(not out,_GRAPH)
        else:
            _check(kind in {"entry","statement","return"} and len(out)==1,_GRAPH)
            if kind!="entry":
                binding = _binding(lang,owner)
                update = None if binding else _assignment(lang,owner)
                if binding or update:
                    target,expr = binding[:2] if binding else update
                    _name(target)
                    slot = unit.bindings.declaration(target)
                    _check(slot in declared,_WRITE)
                    if binding:
                        _check(slot==target and slot not in defined,_WRITE)
                        if binding[2]:
                            mutable.add(slot)
                    elif lang!="python":
                        _check(slot in mutable and defined[slot]&active==active,_WRITE)
                    # Evaluate against the old store, then replace only the
                    # current rows. Rows from the other arm stay untouched.
                    result = evaluate(expr,active)
                    masks[slot] = (masks.get(slot,0)&~active) | result
                    defined[slot] = defined.get(slot,0) | active
                elif markers is not None and owner.type=="expression_statement":
                    if len(markers)>=64:
                        raise Exhausted("event marker limit exceeded")
                    markers.append(_marker(unit,owner,active,names,function,evaluate,positional_calls))
                else:
                    calls |= _atomic(unit,owner,names,function)
            out[0] = out[0][0],active
        for dst,rows in out:
            _check(not live[dst]&rows,_GRAPH)
            live[dst] |= rows
    _check(set(defined)==declared|formals and live[1]==full,_GRAPH)
    return calls
