"""Batch-local source plans for numbered resources. Never store answer states."""
from . import handle_syntax as syntax
from .guarded_events import _check
from .structure import position


def _insert(cache,key,value):
    if len(cache)>=4:
        cache.pop(next(iter(cache)))
    cache[key] = value
    return value


def lookup(plans,callers,file,lang,owner,options):
    page = "key syntax",file,lang
    if page not in plans:
        functions = syntax.module(callers.ev,file,lang,owner)
        _insert(plans,page,(functions,frozenset(functions.values()),{}))
    functions,owners,recent = plans[page]
    if owner not in owners:
        # Preserve the original diagnostic for an unrelated nested owner.
        return None,None
    key = options.get("entry",owner),options["use"],tuple(options["transitions"])
    if key not in recent:
        _insert(recent,key,{})
    return functions,recent[key]


def _highlight(steps,selected):
    """Copy only the path to this observation, leaving the shared tree neutral."""
    start = selected["byteOffset"]["start"]
    for i,step in enumerate(steps):
        span = step["site"]["byteOffset"]
        if not span["start"]<=start<span["end"]:
            continue
        if step["role"]=="test":
            left = _highlight(step["yes"],selected)
            if left is not None:
                chosen = dict(step,yes=left)
            else:
                right = _highlight(step["no"],selected)
                if right is None:
                    return None
                chosen = dict(step,no=right)
        elif step["role"]=="use" and step["site"]==selected:
            chosen = dict(step,role="selected")
        else:
            return None
        return [*steps[:i],chosen,*steps[i+1:]]
    return None


def project(query,entry,node,machine,plan):
    from . import keyed_calls
    if "closure" not in plan:
        locations = {}
        shared = keyed_calls.compile_slice(query,entry,None,locations=locations)
        plan["closure"] = shared,locations
    shared,locations = plan["closure"]
    _check(node in locations,"selected observation not in the entry slice")
    if "traces" not in plan:
        plan["traces"] = keyed_calls.expand(shared)
    selected = position(node)
    index = locations[node]
    program = list(shared)
    body = _highlight(shared[index]["body"],selected)
    _check(body is not None,"missing key observation")
    program[index] = dict(shared[index],body=body)
    return program,keyed_calls.summarize(program,machine,traces=plan["traces"],selected=selected)
