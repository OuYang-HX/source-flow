"""Lower ordinary integer switches and carry scalar state between their arms."""
from . import handle_guards
from .model import children
from .predicates import parts
from .range_program import integer, limit, need
from .structure import position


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


def lower_arms(lower,clauses):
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
        code = lower.block(rows,1,1)
        result.append(dict(site=position(arm.node),labels=values,default=arm.default,transfer=mode,body=code))
    return result


def _code(code,container,path,budget,depth):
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
        prior = loc["byteOffset"]["end"]
        if op=="if":
            for key in ("then","else"):
                _code(step[key],loc,path,budget,depth+1)
        elif op in ("break","exit"):
            need(step is code[-1])
        else:
            need(op=="set","unmodelled switch action")


def validate(arms,lang,site,selected,path):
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
        _code(arm["body"],loc,path,budget,1)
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
