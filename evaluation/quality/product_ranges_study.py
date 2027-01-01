"""Frozen drawing coordinates. Use a separate finite arithmetic interpreter for the hand labels."""
import ast
from collections import Counter
from itertools import product
import json
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from jstring.review import review
from jstring.review_context import context_json
from . import (atlas, branch_probe, call_observations as calls, finite_positions, helper_local_cases,
               linear_cases, product_edges, product_moves, site_panel, site_trial)
from .replay import _check
from .scaling import HERE

ROOT = HERE/"results"/"product_ranges"
MODELS = {"left-edge":786,"right-edge":788,"move":823,"scale":468}
FORMS = {"left-edge":[[1,-1,0]], "right-edge":[[-1,1,-1]], "move":[[1,1,0,0],[-1,-1,1,-1]],
         "scale":[[3,-1,0],[-3,1,0]]}
OLD,NEW = "linear","multiaffine"
QUEUE = "argument-relation"


def _tuple(card,x,y):
    """Interpret just the classroom arithmetic notation. Never run target source."""
    functions = {fn.name:fn for fn in card.helpers}

    def value(node,env):
        if type(node) is ast.Constant and type(node.value) is int:
            return node.value
        if type(node) is ast.Name:
            return env[node.id]
        if type(node) is ast.BinOp:
            a,b = value(node.left,env),value(node.right,env)
            return {ast.Add:a+b,ast.Sub:a-b,ast.Mult:a*b}[type(node.op)]
        _check(type(node) is ast.Call and not node.keywords,"unexpected drawing operation")
        fn = functions[node.func.id]
        local = dict(zip(fn.params.split(),[value(a,env) for a in node.args],strict=True))
        return value(ast.parse(fn.result,mode="eval").body,bind(fn.bindings,local))

    def bind(bindings,env):
        for name,expr in bindings:
            env[name] = value(ast.parse(expr,mode="eval").body,env)
        return env

    slots = bind(card.bindings,dict(x=x,y=y))
    return tuple(value(op,slots) for op in ast.parse(card.argument,mode="eval").body.elts)


def _expected(model,card):
    if card.expected is None:
        return None
    data = [_tuple(card,x,y) for x,y in product(range(1,5),repeat=2)]
    if model=="move":
        _check(all(0<=a<n for a,_,n in data),"invalid starting position")
    columns = [[row[-1]+sum(a*b for a,b in zip(row[:-1],args,strict=True)) for args in data]
               for row in FORMS[model]]
    minima = list(map(min,columns))
    label = tuple(minima) if len(minima)>1 else (minima[0],max(columns[0]))
    _check(label==card.expected,f"check hand arithmetic for {card.family}, expected {label}")
    return dict(margins=minima, ranges=[[min(col),max(col)] for col in zip(*data,strict=True)])


def tasks():
    rows = {}
    groups = product_edges.cards() | product_moves.cards()
    _check(set(groups)=={(m,s) for m in MODELS for s in ("calibration","heldout")},"missing groups")
    for (model,split),cards in groups.items():
        count = Counter()
        forms = FORMS[model]
        for card in cards:
            expected = _expected(model,card)
            label = "unknown" if expected is None else "present" if min(expected["margins"])<0 else "absent"
            count[label] += 1
            for lang,ext in helper_local_cases._EXTENSIONS.items():
                source,_,_ = linear_cases._render(lang,card)
                header = helper_local_cases._header
                params = " ".join("abc"[:len(forms[0])-1])
                source = source.replace(header(lang,"draw","value",False),header(lang,"draw",params,False),1)
                site = ("draw("+card.argument+")").encode()
                pos = source.encode().rindex(site)
                key = "-".join((model,split,lang,card.family))
                options = dict(model=NEW,minParameter=1,maxParameter=4,forms=forms)
                rows[key] = dict(model=model,split=split,language=lang,file="Sketch."+ext,source=source,
                                 fact="argument_relation",options=options,start=pos,end=pos+len(site),
                                 expected=label,values=expected,group="protection" if not expected else "regular")
        _check(count==dict(unknown=2,present=2,absent=2),"unbalanced drawing labels")
    _check(len({(c["language"],c["source"]) for c in rows.values()})==len(rows)==480,"changed or repeated drawings")
    return rows


def witness(c,f):
    values = c["values"]
    if not values:
        return False
    return (f["model"]==NEW and f["site"]["byteOffset"]==dict(start=c["start"],end=c["end"])
            and f["callerCases"]==1 and f["tests"]==[[m>=0 for m in values["margins"]]]
            and all(f["numeric"][k]==v for k,v in values.items()))


def extra(rows,packet):
    earlier = site_panel.score(dict(hits=packet["hits"],answers=packet["baseline"]), rows, MODELS, QUEUE,
                               lambda c,f:witness(c,dict(f,model=NEW)) and f["model"]==OLD,
                               calls.population(rows),calls.RULES)
    counts = Counter()
    for key,item in packet["answers"].items():
        c = rows[key]
        f = item["report"]["items"][0]["after"]["facts"][c["fact"]]
        if c["expected"]=="absent" and f["complete"]:
            counts["correlated"] += int(not all(f["independentTests"]))
    return dict(prior=sum((earlier[m]["total"] for m in MODELS),Counter()), totals=earlier["scan"]["totals"],
                correlated=counts["correlated"])


trial = site_trial.Trial(script=__file__,dependencies=(linear_cases,helper_local_cases,calls,calls.operands_probe,
                         product_edges,product_moves),models=MODELS,rules=calls.RULES,prefix="call",queue=QUEUE,
                         tasks=tasks,witness=witness,root=ROOT,include=lambda r:r["language"] in {"c","cpp"},
                         extra=extra)
observations = trial.observations


def capture(folder):
    rows = tasks()
    files = calls.population(rows)
    times = Counter()
    t = perf_counter_ns()
    hits = finite_positions.collect(files,calls.RULES)
    times["locate"] += perf_counter_ns()-t
    _,reached = finite_positions.account(files,calls.RULES,hits)
    packet = dict(hits=hits,answers={},baseline={})
    for i,(k,c) in enumerate(rows.items()):
        if k not in reached:
            continue
        path,a,b = c["file"],c["start"],c["end"]
        data = c["source"].encode()
        point = dict(file=path,ruleId=calls.label(c),text=data[a:b].decode(),
                     range=dict(byteOffset=dict(start=a,end=b)))
        for mode in ((OLD,NEW) if i%2 else (NEW,OLD)):
            options = dict(c["options"],model=mode)
            t = perf_counter_ns()
            report = review(None,{path:data},[point],whole_match=True,facts=c["fact"],contract=options,
                            include_values=True)
            plain,filtered = context_json(report),context_json(report,queue=QUEUE)
            times[mode] += perf_counter_ns()-t
            packet["answers" if mode==NEW else "baseline"][k] = dict(report=report,plain=len(plain),
                        size=len(filtered),queue=json.loads(filtered)["queue"])
    scores = trial.score(packet)
    folder.mkdir(parents=True,exist_ok=False)
    (folder/"positions.yml").write_bytes(trial.selector)
    atlas._save(folder/"checks.json",dict(engine=engine_digest(),registration=trial.register(),timesNs=times,
                raw=branch_probe.save(folder/"replies.json.gz",packet),scores=atlas._hash(scores)))
    (folder/"layer.json").write_bytes(trial.layer(scores))


if __name__=="__main__":
    results = observations()
    print(results["additional"])
    for name in MODELS:
        print(name,dict(results[name]["total"]))
