"""Lower ordinary integer switches and carry scalar state between their arms."""
from . import handle_guards
from .model import children
from .predicates import parts
from .range_program import integer, limit, merge, need
from .structure import position


def check_bindings(owner,node):
    # A jump can enter from elsewhere. A lexical declaration in a later arm
    # can hide an outer binding even before that declaration executes.
    pending = [owner]
    while pending:
        part = pending.pop()
        need(part.type!="goto_statement","nonlocal switch entry")
        if node.start_byte<=part.start_byte<node.end_byte:
            need(part.type not in ("lexical_declaration","class_declaration","function_declaration",
                 "local_variable_declaration","declaration","short_var_declaration","var_declaration",
                 "const_declaration","type_declaration","continue_statement"),
                 "switch-local bindings or external control transfers")
        pending.extend(children(part))


def selector(node):
    guard = node.child_by_field_name("condition") or node.child_by_field_name("value")
    need(guard and not node.child_by_field_name("initializer"),"expected an ordinary switch selector")
    return handle_guards._unwrap(guard)


def _constant(lower,node):
    term = lower.term(node)
    if term[0]=="int":
        return term[1]
    need(term[0]=="neg" and term[1][0]=="int","expected a signed decimal case label")
    return -term[1][1]


def _body(nodes,depth=0):
    limit(depth<16)
    for item in nodes:
        if item.type in ("statement_list","block","statement_block","compound_statement"):
            yield from _body(children(item),depth+1)
        elif item.type not in ("empty_statement",";"):
            need(item.is_named,"unexpected token in a switch arm")
            yield item


def lower_arms(lower,clauses,depth=0,nesting=0,cutoff=None):
    lang = lower.lang
    limit(len(clauses)<=64)
    result = []
    for i,arm in enumerate(clauses):
        values = [_constant(lower,node) for node in arm.values]
        tokens = parts(arm.node)
        offset = 2 if arm.default or lang=="java" else 3
        rows = list(_body(tokens[offset:]))
        mode = "stop" if arm.arrow or lang=="go" else "next"
        if lang=="go" and rows and rows[-1].type=="fallthrough_statement":
            fall = rows.pop()
            need(i+1<len(clauses) and fall.parent.parent==arm.node,"expected a final top-level fallthrough")
            mode = "explicit"
        # Preserve all dispatch keys. A later body cannot flow backwards
        # to the single earlier observation in this prefix.
        lower.switch_depth += 1
        try:
            skip = cutoff is not None and arm.node.start_byte>=cutoff
            code = [] if skip else lower.block(rows,depth+1,nesting)
        finally:
            lower.switch_depth -= 1
        result.append(dict(site=position(arm.node),labels=values,default=arm.default,transfer=mode,body=code))
    return result


def _code(code,container,path,budget,depth,program=False):
    """Validate source containment and reject transfers to unknown destinations."""
    from .range_callers import _inside
    from .review_observations import _point
    limit(depth<=12)
    need(type(code) is list)
    prior = container["byteOffset"]["start"]
    for step in code:
        budget[0] -= 1
        limit(budget[0]>=0)
        loc,op = step["at"],step["op"]
        need(_point(loc,path) and _inside(container,loc) and prior<=loc["byteOffset"]["start"])
        if program and op=="invoke":
            # The invocation precedes its containing assignment in the IR.
            continue
        prior = loc["byteOffset"]["end"]
        if op=="if":
            for key in ("then","else"):
                _code(step[key],loc,path,budget,depth+1,program)
        elif op in ("break","exit") or program and op in ("observe","return"):
            need(step is code[-1])
        else:
            need(op=="set" or program and op in ("visit","switch","while"),"unmodelled switch action")


def validate(arms,lang,site,selected,path,*,program=False):
    from .range_callers import _inside
    from .review_observations import _point
    need(type(arms) is list and len(arms)<=64 and _point(selected,path) and _inside(site,selected))
    prior = selected["byteOffset"]["end"]
    keys,default,budget = {},None,[128]
    for i,arm in enumerate(arms):
        loc = arm["site"]
        need(_point(loc,path) and _inside(site,loc) and prior<=loc["byteOffset"]["start"])
        prior = loc["byteOffset"]["end"]
        labels,mode = arm["labels"],arm["transfer"]
        need(type(labels) is list and len(labels)<=64 and arm["default"] is (not labels))
        if arm["default"]:
            need(default is None,"duplicate default")
            default = i
        for label in labels:
            need(integer(label) and label not in keys,"duplicate or invalid case value")
            keys[label] = i
        if lang=="go":
            need(mode=="stop" or mode=="explicit" and i+1<len(arms))
        elif lang=="java":
            need(mode in ("stop","next") and mode==arms[0]["transfer"],"mixed switch label forms")
        else:
            need(mode=="next")
        _code(arm["body"],loc,path,budget,1,program)
    return keys,default


def walk(machine,arms,start,state):
    """Trace one reached input. A transfer across bare labels is still one crossing."""
    visited = []
    if start is None:
        return visited
    for i in range(start,len(arms)):
        arm = arms[i]
        if arm["body"]:
            visited.append(i)
            exits,other = [],[]
            active = machine.run(arm["body"],[state],control=(exits,other))
            need(not other and len(exits)+len(active)<=1)
            if not active:
                break
            state, = active
        if arm["transfer"]=="stop":
            break
    return visited


def lower_step(lower,node,depth,nesting,inside):
    from . import switch_routes
    owner = lower.stack[-1]
    check_bindings(owner,node)
    # The enclosing integer procedure has already checked its module. Keep
    # a complete native translation unit for indirect labels and directives.
    root = owner.parent if lower.lang in ("c","cpp") else owner
    try:
        clauses = switch_routes.direct_clauses(node,lower.lang,root,root.text if lower.lang in ("c","cpp") else b"")
    except switch_routes._Unknown as exc:
        limit(str(exc)!=switch_routes._LIMIT)
        need(False,str(exc))
    expr = selector(node)
    value = lower.term(expr)
    cutoff = lower.target.end_byte if inside and not lower.observer else None
    arms = lower_arms(lower,clauses,depth,nesting,cutoff)
    return dict(op="switch",dialect=lower.lang,at=position(node),selector=position(expr),
                value=value,arms=arms)


def inspect(step,path):
    from .switch_routes import _LANGUAGE
    need(step["dialect"] in _LANGUAGE)
    return validate(step["arms"],step["dialect"],step["at"],step["selector"],path,program=True)


def partition(form,lo,hi,keys,default):
    """Inverse images of case constants partition even a full signed range."""
    slope,bias = form
    if not slope:
        yield lo,hi,keys.get(bias,default)
        return
    hits = []
    for key,index in keys.items():
        x,rem = divmod(key-bias,slope)
        if not rem and lo<=x<=hi:
            hits.append((x,index))
    cursor = lo
    for x,index in sorted(hits):
        if cursor<x:
            yield cursor,x-1,default
        yield x,x,index
        cursor = x+1
    if cursor<=hi:
        yield cursor,hi,default


def execute(machine,step,states,depth,returns):
    """Merge disjoint entries with the prior arm's normal continuation."""
    need(step["dialect"]==machine.lang)
    keys,default = inspect(step,"integer-switch")
    arms = step["arms"]
    entries = [[] for _ in arms]
    done,flow = [],[]
    for state in states:
        lo,hi,env = state
        selector_form = machine.term(step["value"],state)
        for start,end,index in partition(selector_form,lo,hi,keys,default):
            (done if index is None else entries[index]).append((start,end,env))
    for arm,rows in zip(arms,entries,strict=True):
        active = merge(flow+rows)
        flow = []
        if not active:
            continue
        other = []
        live = machine.run(arm["body"],active,depth+1,returns,(done,other))
        need(not other,"continue outside a supported loop")
        if arm["transfer"]=="stop":
            done.extend(live)
        else:
            flow = live
    return merge(done+flow)
