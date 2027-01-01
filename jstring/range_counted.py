"""Lower counter loops and finite Python/Rust ranges to the shared loop machine."""
from . import handle_guards, handle_syntax
from .model import children
from .name_checks import _name
from .predicates import parts
from .range_program import limit, need
from .structure import position


def _slot(lower,name=None):
    i = len(lower.ids)
    limit(i<32)
    if name is None:
        name = ("counter",i)
    need(name not in lower.ids,"unconfirmed loop counter shadow")
    lower.ids[name] = i
    return i


def _range(lower,node):
    name,args = handle_syntax.call(node,"python")
    need(name==b"range" and 1<=len(args)<=3,"expected a direct integer range")
    root = lower.stack[-1].parent
    limit(root.descendant_count<=8192 and root.end_byte<=262144)
    need(root.type=="module" and all(n.type=="function_definition" for n in children(root)),
         "unconfirmed builtin range")
    stack = [root]
    while stack:
        part = stack.pop()
        if part.type=="identifier" and part.text==b"range":
            need(part.parent.type=="call" and part.parent.child_by_field_name("function")==part,
                 "shadowed builtin range")
        stack.extend(children(part))
    start = lower.term(args[0]) if len(args)>1 else ["int",0]
    stop = lower.term(args[int(len(args)>1)])
    step = lower.term(args[2]) if len(args)==3 else ["int",1]
    sign = 1
    if step[0]=="neg":
        sign,step = -1,step[1]
    need(step[0]=="int" and step[1]>0,"expected a fixed nonzero range step")
    return start,stop,"<" if sign==1 else ">",sign*step[1]


def _iterable(lower,tokens,body):
    py = lower.lang=="python"
    need(len(tokens)==(6 if py else 5) and tokens[2].type=="in" and
         (not py or tokens[4].type==":"),"expected an ordinary integer range")
    variable,iterable = tokens[1],tokens[3]
    key = _name(variable)
    if py:
        start,stop,op,step = _range(lower,iterable)
    else:
        fields = parts(iterable)
        need(iterable.type=="range_expression" and len(fields)==3 and fields[1].type in ("..","..="),
             "expected a bounded Rust range")
        start,stop = lower.term(fields[0]),lower.term(fields[2])
        op,step = ("<" if fields[1].type==".." else "<="),1
    # Range endpoints are captured once. Reassigning the Python iteration
    # variable affects its value after exit but does not change the iterator.
    counter,end = _slot(lower),_slot(lower)
    dest = lower.ids[key] if py and key in lower.ids else _slot(lower,key)
    if not py:
        lower.fixed.add(key)
    at = position(iterable)
    lower.buffer.extend([dict(op="set",slot=counter,value=start,at=at),
                         dict(op="set",slot=end,value=stop,at=at)])
    first = [dict(op="set",slot=dest,value=["read",counter],at=position(variable))]
    update = dict(op="set",slot=counter,value=["+",["read",counter],["int",step]],at=at)
    return (None if py else key),[op,["read",counter],["read",end]],first,update,(
            handle_guards._block(body,lower.lang,tokens[4] if py else None)),len(lower.ids)


def _classic(lower,tokens,body):
    from .range_loops import update
    if lower.lang=="go":
        need(len(tokens)==3 and tokens[1].type=="for_clause")
        header = parts(tokens[1])
        need(len(header)==5 and header[1].type==header[3].type==";")
        init,test,post = header[0],header[2],header[4]
    else:
        need(len(tokens)==8 and tokens[1].type=="(" and tokens[4].type==";" and tokens[6].type==")",
             "expected a counter declaration, condition and update")
        init,test,post = tokens[2],tokens[3],tokens[5]
    name,_,mode = handle_syntax.statement(init,lower.lang)
    key = _name(name)
    need(mode=="mutable" and key not in lower.ids,"expected a fresh mutable loop counter")
    initial = lower.store(init,0)
    lower.buffer.append(initial)
    before = len(lower.ids)
    predicate = lower.test(handle_guards._unwrap(test))
    # The update executes after every normal or continue path, never on break.
    outer,lower.buffer = lower.buffer,[]
    change = update(lower,post) or lower.store(post,1)
    need(not lower.buffer and change["slot"]==initial["slot"],"expected a direct update to the loop counter")
    lower.buffer = outer
    return key,predicate,[],change,handle_guards._block(body,lower.lang),before


def counted(lower,row,expr,depth,nesting):
    tokens = parts(expr)
    body = expr.child_by_field_name("body")
    need(body and body==tokens[-1] and tokens[0].type=="for")
    header = _iterable if lower.lang in ("python","rust") else _classic
    key,test,prologue,post,rows,before = header(lower,tokens,body)
    code = prologue+lower.block(rows,depth+1,nesting+1)
    if key is not None:
        slot = lower.ids.pop(key)
        lower.ids["retired",slot] = slot
        lower.fixed.discard(key)
    scratch = [key for key in lower.ids if type(key) is int and key>=before]
    # Charge instructions synthesized from the header as well as source rows.
    for _ in range(2+2*len(prologue)):
        lower.shared.charge()
    return dict(op="while",test=test,body=code,at=position(row),scratch=scratch,post=post)
