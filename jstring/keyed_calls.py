"""Compile a closed slice of direct numeric calls and observe every selected visit."""
from . import handle_syntax as syntax,keyed_states
from .arguments import _at
from .guarded_events import _check
from .handle_exits import bare_return
from .handle_guards import split
from .handle_protocol import _bounded
from .structure import position

NOTE = ("one explicit same-file entry, direct acyclic helpers with zero tests, "
        "state persists across normal helper returns, count every visit to the selected site")
DEPTH,FUNCTIONS,STEPS = 7,32,256


def check_depth(edges):
    """Check longest depth even for previously visited callees of a DAG."""
    heights,active = {},set()
    def depth(i):
        _check(i not in active,"recursive key calls")
        if i not in heights:
            active.add(i)
            n = 1+max((depth(j) for j in edges[i]),default=0)
            active.remove(i)
            _bounded(n<=DEPTH,"key call depth exceeded")
            heights[i] = n
        return heights[i]
    depth(0)
    _check(len(heights)==len(edges),"detached key procedures")


def compile_slice(context,entry,selected,*,locations=None):
    root = context.functions.get(entry)
    _check(root is not None,"missing key entry")
    program,indices,active = [],{},set()
    edges = []
    remaining = STEPS
    found = False

    def function(fn):
        _check(fn not in active,"recursive key calls")
        if fn in indices:
            return indices[fn]
        _bounded(len(program)<FUNCTIONS and len(active)<DEPTH,"key invocation limit exceeded")
        number = len(program)
        indices[fn] = number
        active.add(fn)
        params,keys,rows = context.procedure(fn)
        env = {k:-i-1 for i,k in enumerate(keys)}
        record = dict(scope=_at(context.file,fn),parameters=[position(p) for p in params])
        program.append(record)
        edges.append(set())

        def block(items,depth):
            nonlocal remaining,found
            _bounded(depth<=8,"key branch depth exceeded")
            result = []
            for stmt in items:
                remaining -= 1
                _bounded(remaining>=0,"key instruction limit exceeded")
                if context.lang=="python" and stmt.type=="pass_statement":
                    continue
                if bare_return(stmt,context.lang):
                    result.append(dict(role="return",site=position(stmt)))
                    continue
                test = split(stmt,context.lang,keys)
                if test is not None:
                    i,eq,yes,no = test
                    result.append(dict(role="test",site=position(stmt),parameter=i,equal=eq,
                                       yes=block(yes,depth+1),no=block(no,depth+1)))
                    continue
                dest,expr,mode = syntax.statement(stmt,context.lang)
                _check(dest is None and mode=="call","expected direct key actions")
                name,args = syntax.call(expr,context.lang)
                name = name.decode("ascii")
                actual = [context.number(a,env) for a in args]
                step = dict(site=position(expr),args=actual)
                if name in context.external:
                    _check(len(actual)==1,"expected unary key actions")
                    if name==context.use:
                        step.update(role="selected" if expr==selected else "use")
                        found |= expr==selected
                        if locations is not None:
                            locations[expr] = number
                    else:
                        step.update(role="transition",operation=context.operations[name])
                else:
                    other = context.functions.get(name)
                    _check(other is not None,"unknown key callee")
                    target = context.resolver.resolve(context.file,expr)
                    _check(target.file==context.file and target.unit==other and tuple(args)==tuple(target.arguments),
                           "ambiguous key helper")
                    params,_,_ = context.procedure(other)
                    _check(len(actual)==len(params),"key arity mismatch")
                    step.update(role="call",target=function(other))
                    edges[number].add(step["target"])
                result.append(step)
            return result

        record["body"] = block(rows,0)
        active.remove(fn)
        return number

    function(root)
    check_depth(edges)
    _check(found or locations is not None,"selected observation not in the entry slice")
    return program


def expand(program):
    arity = len(program[0]["parameters"])
    _bounded(arity<=4,"key entry parameter limit exceeded")
    remaining = 8192
    memo = {}

    def events(fn,args,row,depth):
        nonlocal remaining
        _bounded(depth<=DEPTH,"key call depth exceeded")
        # A transfer is an ordered event sequence, independent of the incoming
        # state. Preserve actual aliases and the relevant zero bits in the key.
        zeros = tuple(k==0 or k<0 and not row & (1<<(arity+k)) for k in args)
        descriptor = (fn,args,zeros)
        if descriptor in memo:
            return memo[descriptor]
        output = []
        def run(block):
            nonlocal remaining
            for step in block:
                remaining -= 1
                _bounded(remaining>=0,"key invocation work exceeded")
                role = step["role"]
                if role=="return":
                    return True
                if role=="test":
                    arm = "yes" if zeros[step["parameter"]]==step["equal"] else "no"
                    if run(step[arm]):
                        return True
                    continue
                actual = tuple(args[-k-1] if k<0 else k for k in step["args"])
                if role=="call":
                    tail = events(step["target"],actual,row,depth+1)
                    remaining -= len(tail)
                    _bounded(remaining>=0 and len(output)+len(tail)<=96,"key expansion limit exceeded")
                    output.extend(dict(event,sites=[step["site"],*event["sites"]]) for event in tail)
                else:
                    event = dict(role=role,key=actual[0],sites=[step["site"]])
                    if role=="transition":
                        event["operation"] = step["operation"]
                    output.append(event)
                    _bounded(len(output)<=96,"key event limit exceeded")
            return False
        run(program[fn]["body"])
        memo[descriptor] = output
        return output

    args = tuple(-i-1 for i in range(arity))
    return [events(0,args,row,1) for row in range(1<<arity)]


def summarize(program,machine,*,traces=None,selected=None):
    arity = len(program[0]["parameters"])
    if traces is None:
        traces = expand(program)
    visits,masks,matching = [],[],[]
    witness = None
    for row,trace in enumerate(traces):
        if selected is not None:
            trace = [dict(e,role="selected") if e["role"]=="use" and e["sites"][-1]==selected else e
                     for e in trace]
        visits.append(sum(e["role"]=="selected" for e in trace))
        mask,bad = keyed_states.visits(machine,trace,arity,row)
        masks.append(mask)
        if bad:
            matching.append(row)
            if witness is None:
                witness = dict(bad,row=row)
    return dict(inputs=1<<arity,visits=visits,stateMasks=masks,matching=matching,
                comparison="present" if matching else "absent",witness=witness)
