"""Bounded finite-domain transfer for structured pre-test loops."""
from . import handle_guards
from .model import children
from .name_checks import _name
from .predicates import parts
from .range_program import limit, merge, need
from .structure import position


def _one(node):
    items = children(node)
    need(len(items)==1)
    return items[0]


def _unpack(stmt):
    return _one(stmt) if stmt.type=="expression_statement" else stmt


def update(lower,row):
    """Only standalone integer updates on a confirmed mutable binding."""
    expr = _unpack(row)
    tokens = parts(expr)
    if expr.type in ("inc_statement","dec_statement","update_expression"):
        need(len(tokens)==2)
        target,sign = tokens if tokens[0].type=="identifier" else reversed(tokens)
        need(sign.type in ("++","--"))
        op,value = sign.type[0],["int",1]
    elif (expr.type in ("assignment_statement","compound_assignment_expr","augmented_assignment",
                       "augmented_assignment_expression","assignment_expression")
          and len(tokens)==3 and tokens[1].type in ("+=","-=","*=","%=","/=","//=")):
        target,sign,rhs = tokens
        if lower.lang=="go":
            target,rhs = _one(target),_one(rhs)
        op,value = sign.type[:-1],lower.term(rhs)
    else:
        return None
    key = _name(target)
    need(key in lower.ids and key not in lower.fixed,"expected a mutable integer variable")
    dest = lower.ids[key]
    return dict(op="set",at=position(row),slot=dest,value=[op,["read",dest],value])


def control(row):
    stmt = _unpack(row)
    if stmt.type not in ("break_statement","continue_statement","break_expression","continue_expression"):
        return None
    tokens = [s.type for s in parts(stmt)]
    op = stmt.type.split("_")[0]
    need(tokens in ([op],[op,";"]),"unsupported labelled loop control")
    return dict(op=op,at=position(row))


def lower_loop(lower,row,depth,nesting):
    lang = lower.lang
    expr = _unpack(row) if lang=="rust" else row
    counted = expr.type in ("for_statement","for_expression") and (
        lang!="go" or any(n.type=="for_clause" for n in children(expr)))
    if not counted and expr.type!={"rust":"while_expression","go":"for_statement"}.get(lang,"while_statement"):
        return None
    limit(nesting<4)
    if lower.target is not None and lower.observer is None:
        need(not (row.start_byte<=lower.target.start_byte and lower.target.end_byte<=row.end_byte),
             "observation inside repeated execution")
    if counted:
        from .range_counted import counted as counter_loop
        return counter_loop(lower,row,expr,depth,nesting)
    tokens = parts(expr)
    body = expr.child_by_field_name("body")
    colon = None
    if lang=="python":
        need(len(tokens)==4 and tokens[2].type==":","unsupported while alternative")
        colon = tokens[2]
    else:
        need(len(tokens)==3)
    need(body and body==tokens[-1] and tokens[0].type==("for" if lang=="go" else "while"))
    before = len(lower.ids)
    test = lower.test(handle_guards._unwrap(tokens[1]))
    statements = handle_guards._block(body,lang,colon)
    code = lower.block(statements,depth+1,nesting+1)
    scratch = [key for key in lower.ids if type(key) is int and key>=before]
    return dict(op="while",test=test,body=code,at=position(row),scratch=scratch)


def repeat(machine,step,states,depth,returns):
    need(machine.finite,"loops require an explicit finite input domain")
    slots = step["scratch"]
    need(type(slots) is list and len(slots)<=32 and all(type(i) is int and 0<=i<32 for i in slots)
         and slots==sorted(set(slots)))
    need(all(env[i] is None for _,_,env in states for i in slots),"loop temporary overlaps a live slot")
    done = []
    visits = 0
    while states:
        machine.charge(depth)
        if visits and slots:
            states = [(a,b,tuple(None if i in slots else v for i,v in enumerate(env)))
                      for a,b,env in states]
        active,leave = machine.split(step["test"],states)
        done.extend(leave)
        if not active:
            break
        visits += 1
        limit(visits<=64)
        again = []
        rest = machine.run(step["body"],active,depth+1,returns,(done,again))
        states = merge(again+rest)
        if "post" in step:
            need(step["post"]["op"]=="set")
            states = machine.run([step["post"]],states,depth+1,returns)
    return merge(done)
