"""Inline text choices instantiated in the containing invocation's value frame."""
from .arguments import _at
from .decision_errors import Exhausted
from .word_alternatives import _condition
from .word_branches import _bits, _inside, need
from .word_conditions import _MAX, local_paths


def capture(query,node,row,frame,*,condition=None,form=None):
    file,unit,invocation = (query.file,query.unit,None) if frame is None else (
        frame.target.file,frame.unit,frame.call)
    paths = local_paths(query,file,unit,query.contract)
    paths.slots,paths.in_helper,paths.frame = {},True,frame
    if condition is None:
        condition = _condition(node,unit.lang)
    mask = paths.test(condition)
    # Use the actual parameter read in this invocation. A declaration alone
    # would conflate two calls with different arguments.
    ids = [query.visit(part,1,frame)[0] for part in paths.slots]
    for test in paths.tests:
        test["node"] = ids[test["node"]]
    entry = dict(node=row["id"],frame=invocation,site=_at(file,condition),count=len(paths.tests))
    if form:
        entry["form"] = form
    query.branch.helpers.append((entry,mask,paths.tests,paths.patterns))
    if len(query.branch.helpers)>_MAX:
        raise Exhausted("conditional helper limit exceeded")
    return paths.slots


def finish(branch,stage,paths):
    if not branch.helpers:
        return
    tests = stage["tests"]
    base = len(tests)
    for _,_,items,patterns in branch.helpers:
        tests.extend(items)
        paths.patterns.extend(patterns)
    if len(tests)>_MAX:
        raise Exhausted("conditional helper test limit exceeded")
    repeat = 1<<(len(tests)-base)
    stage["gate"] *= repeat
    if "helpers" in branch.program:
        return
    for step in (*branch.steps,*branch.inline.values()):
        if "test" in step:
            step["test"] *= repeat
    extra = branch.program["helpers"] = []
    for item,truth,_,_ in branch.helpers:
        width = 1<<item["count"]
        test = _bits(truth,width)
        full = "".join(test[(row>>base) & (width-1)] for row in range(1<<len(tests)))
        extra.append(dict(item,test=full))
        base += item["count"]


def _target(nodes,index,owner):
    """Check the complete nesting chain, including inner calls in other files."""
    from .review_inputs import _member, _site
    need(type(index) is int and 0<=index<len(nodes))
    result = nodes[index]["target"]
    for _ in range(6):
        call = nodes[index]
        need(call["kind"]=="call-return" and _site(call["target"])
             and _member(call["target"],call["returned"]) and _site(call["site"]))
        if "frame" not in call:
            need(_member(owner,call["site"]))
            return result,call["site"]
        parent = call["frame"]
        need(type(parent) is int and 0<=parent<index and _member(nodes[parent]["target"],call["site"]))
        index = parent
    raise Exhausted("conditional helper nesting limit exceeded")


def verify(stage,nodes,items,tests,active,activations,choices):
    """Bind each predicate to its own return or local initializer in the callee."""
    from .word_alternatives import verify as alternative
    steps = stage["flow"]["steps"]
    owners = {}
    for part in items:
        k,frame,n = part["node"],part["frame"],part["count"]
        need(type(k) is int and 0<=k<len(nodes) and k not in choices and type(n) is int and 1<=n<=_MAX)
        computed = part.get("form")=="predicate"
        if frame is None:
            need(computed and "frame" not in nodes[k])
            owner,site = stage["owner"],nodes[k]["site"]
        else:
            owner,site = _target(nodes,frame,stage["owner"])
            need(frame<k and nodes[k].get("frame")==frame)
        matches = [i for i,s in enumerate(steps) if i and _inside(s["site"],site)]
        need(len(matches)==1)
        pc = matches[0]
        if computed:
            need(nodes[k]["kind"]=="predicate-value" and part["site"]==nodes[k]["site"]
                 and _inside(owner,part["site"]))
        else:
            alternative(part,dict(site=owner),nodes,_inside,frame=frame)
        start = len(activations)
        end = start+n
        need(end<=len(tests))
        for j in range(start,end):
            need(_inside(part["site"],tests[j]["site"]))
            activations.append(active[pc])
            if frame is not None:
                owners[j] = frame
        if computed:
            expected = list(dict.fromkeys(t["node"] for t in tests[start:end]))
            need([e["to"] for e in nodes[k]["edges"]]==expected)
        truth = part["test"]
        mask = ((1<<n)-1)<<start
        need(type(truth) is str and len(truth)==len(stage["gate"]) and not set(truth)-{"0","1"}
             and all(c==truth[i & mask] for i,c in enumerate(truth)))
        choices[k] = tuple((c=="1" if computed else int(c=="0")) if active[pc] & (1<<i) else None
                           for i,c in enumerate(truth))
    return owners
