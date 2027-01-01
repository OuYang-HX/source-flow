"""Project per-row results and replay conditional structural evidence."""
from __future__ import annotations

import re

from .arguments import _at
from .shape_layout import ASSUMPTIONS
from .shape_paths import FRAMES, LANGUAGES, OPERATIONS, explore
from .shape_schema import NODES, STEPS, checked_copy, compile_schema, digest, limit, need, solve

_NOTE = ("closed direct calls in the supplied snapshot with the declared boolean input positions, "
         "ordinary execution without hidden writes, deferred calls or exceptional exits")


def bind(config):
    from .contracts import _array, _int, _require, _shape
    _shape(config,"booleanInputs","helpers")
    _require(config["helpers"]=="direct","expected direct helpers")
    positions = [_int(v,0,7) for v in _array(config["booleanInputs"],4)]
    _require(positions==sorted(set(positions)),"expected unique ordered boolean positions")
    return dict(helpers="direct",booleanInputs=positions)


def _tag(f):
    return digest([f[k] for k in ("schemaTag","schema","index","site","argument","flow","helpers",
                                  "routes","variants","sourceSteps")])


def _summary(routes,variants,source_steps):
    reached,matching = [],[]
    issue = None
    steps,nodes = source_steps,0
    for i,(state,_,_) in enumerate(routes):
        if state!=-1:
            reached.append(i)
            result = variants[state]
            nodes += result["nodes"]
            steps += result["steps"]
            if not result["valid"]:
                issue = issue or result["issue"]
                matching.append(i)
    need(reached,"no reached call in the declared domain")
    limit(nodes<=NODES*4 and steps<=STEPS*2)
    return dict(inputs=len(routes),reached=reached,matching=matching,nodes=nodes,steps=steps,
                issue=issue,valid=not matching,comparison="present" if matching else "absent")


def describe(view,file,site,lang,contract,assumptions,plans=None,source_key=None):
    schema,index,flow = contract["schema"],contract["index"],contract["flow"]
    rule,fields,domain = compile_schema(schema)
    routes,variants,known = [],[],{}
    cached = plans.get(source_key) if plans is not None else None
    if cached is None:
        rows = explore(view,file,site,lang,contract)
        saved = []
    else:
        argument,helpers,steps,rows = cached
    for run,reached,value,hops,writes in rows:
        if plans is not None and cached is None:
            # Keep no resolver, heap, interpreter or mutable report in a hit.
            saved.append((None,reached,value,hops,writes))
        state = -1
        if reached:
            keys = fields.copy()
            shape,data = domain.project(value,keys)
            lengths = [len(k) for k in keys]
            key = digest([shape,data,lengths])
            if key not in known:
                summary = solve(rule,shape,lengths,domain,data)
                known[key] = len(variants)
                variants.append(dict(lengths=lengths,shape=shape,domain=data,**summary))
            state = known[key]
        routes.append([state,hops,writes])
    if cached is None:
        steps,helpers,argument = run.steps,run.helpers(),_at(file,run.args[index])
    result = _summary(routes,variants,steps)
    if plans is not None and cached is None:
        plans.clear()
        plans[source_key] = argument,helpers,steps,saved
    extra = {}
    if "layout" in contract:
        extra["layout"] = contract["layout"]
        assumptions.append(ASSUMPTIONS[contract["layout"]])
    f = dict(kind="value-schema",complete=True,status="solved",reasons=[],assumptions=assumptions+[_NOTE],
             index=index,flow=flow,site=_at(file,site),argument=argument,
             schemaTag=digest(schema),schema=rule,annotations=sorted(domain.annotations),
             routes=routes,helpers=helpers,sourceSteps=steps,variants=variants,**result,**extra)
    f["evidenceTag"] = _tag(f)
    return f


def _helper(row):
    from .review_inputs import _site
    if type(row) is not dict or row.keys()!={"call","target"}:
        return False
    return all(_site(point) and point.keys()=={"file","line","byteOffset"}
               and point["byteOffset"].keys()=={"start","end"} and len(point["file"])<=4096
               for point in row.values())


def _replay(f,side,path,assumptions):
    from .review_inputs import _site, _member
    from .review_observations import _point
    lang = side["language"]
    layout = {"java":"java-collections","go":"go-composite"}.get(lang)
    need(lang in LANGUAGES and f.get("layout")==layout)
    if layout:
        assumptions.append(ASSUMPTIONS[layout])
    need(f["assumptions"]==assumptions+[_NOTE])
    site,argument = f.get("site"),f.get("argument")
    need(_point(side,path) and side.get("matchByteOffset")==side["byteOffset"]
         and _site(site) and site["file"]==path and site["line"]==side["line"]
         and site["byteOffset"]==side["byteOffset"] and _member(site,argument)
         and argument["byteOffset"]["end"]<site["byteOffset"]["end"] and argument["line"]>=site["line"])
    flow = bind(f.get("flow"))
    need(type(f.get("index")) is int and 0<=f["index"]<=7 and type(f.get("schemaTag")) is str
         and re.fullmatch("[0-9a-f]{64}",f["schemaTag"]) and type(f.get("evidenceTag")) is str)
    rule,fields,domain = compile_schema(checked_copy(f.get("schema")),replay=True)
    need(f["schema"]==rule and f.get("annotations")==sorted(domain.annotations))
    cases = 1<<len(flow["booleanInputs"])
    routes,variants,helpers = f.get("routes"),f.get("variants"),f.get("helpers")
    need(type(variants) is list and 1<=len(variants)<=cases and type(routes) is list and len(routes)==cases
         and type(helpers) is list and len(helpers)<=FRAMES and all(_helper(k) for k in helpers))
    states,events = set(),set()
    total = 0
    for row in routes:
        need(type(row) is list and len(row)==3)
        state,hops,writes = row
        need(type(state) is int and -1<=state<len(variants) and type(writes) is int and 0<=writes<=OPERATIONS)
        need(type(hops) is list and len(hops)<=FRAMES and all(type(k) is int and 0<=k<len(helpers) for k in hops))
        if state!=-1:
            states.add(state)
        events.update(hops)
        total += len(hops)
    need(total<=FRAMES and len(states)==len(variants) and len(events)==len(helpers))
    for item in variants:
        need(type(item) is dict and type(item.get("steps")) is int and type(item.get("nodes")) is int)
        lengths = item.get("lengths")
        summary = solve(rule,item.get("shape"),lengths,domain,item.get("domain"))
        keys = {"k"+str(i) for i in range(len(lengths))}
        need(set(fields)<=keys and (domain.active or set(fields)==keys))
        need(item.keys()==summary.keys()|{"shape","lengths","domain"} and item["valid"] is True
             and all(item[k]==v for k,v in summary.items()))
    need(type(f.get("sourceSteps")) is int and 1<=f["sourceSteps"]<=OPERATIONS)
    summary = _summary(routes,variants,f["sourceSteps"])
    need(f.get("valid") is True and all(type(f.get(k)) is int for k in ("inputs","steps","nodes"))
         and type(f.get("reached")) is list and all(type(i) is int for i in f["reached"])
         and all(k in f and f[k]==v for k,v in summary.items()) and f["evidenceTag"]==_tag(f))
    return None,(f["index"],f["schemaTag"],rule,layout,flow)


def check(f,side,path,assumptions):
    try:
        return _replay(f,side,path,assumptions)
    except (RecursionError,ValueError,TypeError):
        return "unverified",None
