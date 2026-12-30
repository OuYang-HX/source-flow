"""Repeat the positional fact panels. Only original, hash-checked Go fixture text is read."""
from __future__ import annotations

import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest, protocol
from . import (argument_shape as arity, argument_slots as slots, argument_sources as routes,
               assignment_pairs as pairs, class_state as fields, classroom_positions as anchors,
               equivalent, input_contexts as inputs, named_inputs as keys, numeric, overload_trial,
               partitions, position_examples as examples, replay_compare)
from .replay import _check, _json, _write
from .structural import _save, _sha

ROOT = Path(__file__).resolve().parent
LOCK = "8a7993ff04526d6d32cc3f8dc2a61714bbeb485fa01d67907ae1e82715d01479"
FROZEN = ROOT/"results"/"positions"


def _load(file):
    return json.loads(file.read_bytes())


def registration():
    raw = (ROOT/"positions_lock.json").read_bytes()
    _check(_sha(raw)==LOCK,"changed positional registration")
    lock = json.loads(raw)
    ref = lock["frozen"]
    _check(_sha(_json(ref))==lock["identity"] and ref["protocol"]==protocol() and
           ref["examples"]==examples.manifest() and ref["overload"]==overload_trial.verify()["manifestSha256"],
           "changed positional protocol")
    for module,digest in ref["files"].items():
        _check(_sha((ROOT/(module+".py")).read_text(encoding="utf-8").encode())==digest,
               "changed positional observer "+module)
    return lock


def historical(path=FROZEN):
    """Keep exact bytes even for the first adapter's two frontend failures."""
    lock = registration()
    data = (path/"observations.json.gz").read_bytes()
    _check(_sha(data)==lock["archive"],"unexpected historical responses")
    raw = gzip.decompress(data)
    _check(_sha(raw)==lock["unpacked"],"changed unpacked data")
    offset = 0
    panels = {}
    for row in lock["first"]:
        group = panels.setdefault(row["panel"],{})
        end = offset+row["bytes"]
        _check(_sha(raw[offset:end])==row["sha256"] and row["step"] not in group,"invalid history entry")
        group[row["step"]] = json.loads(raw[offset:end])
        offset = end
    _check(offset==len(raw),"unused historical bytes")
    return panels


def _stable(report, timings):
    record = report.copy()
    for k in ("timesMs","coldNs","repeatNs"):
        if k in record:
            timings[k] = record.pop(k)
    record.pop("reverse",None)
    return record


def _observe(out, timers, name, fun):
    replies = []
    group = timers[name] = []
    for direction in (False,True):
        times = {}
        group.append(times)
        start = perf_counter_ns()
        data = fun(direction)
        times["wallNs"] = perf_counter_ns()-start
        replies.append(_stable(data,times))
    _check(_json(replies[0])==_json(replies[1]), "changed response order "+name)
    return _save(out,name,replies[0])


def comparison(current,history):
    """All response fields must match. Ignore only entry-point names, run order and clocks."""
    purposes = {"routes":("routes","first"),"inputs":("inputs","first"),"fields":("fields","first"),
                "slots":("slots","first"),"keys":("keys","first"),"arity":("arity","first"),
                "go":("go","first-hand"),"upstream":("go","first-upstream")}
    for name,(group,kind) in purposes.items():
        old = _stable(history[group][kind],{})
        new = current[name].copy()
        for k in {"mode","engine","facts"}:
            if k in old:
                _check(k in new,"missing protocol field")
                del old[k],new[k]
        if name=="arity":
            _check(old.pop("comparison")==arity.compare(history["arity"]["baseline"],new),
                   "changed arity comparison")
        _check(_json(old)==_json(new),"changed registered answer "+name)


def _sample(out):
    questions,labels = examples.freeze()
    inventory = examples.population(questions)
    rules = examples.SELECTORS
    hits = _save(out,"positions",anchors.collect(inventory,rules))
    (out/"positions.yml").write_bytes(anchors.render(rules))
    stats,reached = anchors.account(inventory,rules,hits)
    results = examples.predict(questions)
    _check(results==examples.predict(questions,True),"changed example order")
    records = {item["id"]:item for item in _save(out,"examples",results)}
    _check(len(records)==len(questions),"duplicate example response")
    counts = Counter()
    for q,y in zip(questions,labels,strict=True):
        grade,_ = examples.grade(q,y,records[q["id"]])
        counts[grade if q["id"] in reached else "missing-anchor"] += 1
    return dict(positions=stats,grades=counts)


def run(out,go,history=FROZEN):
    engine = engine_digest()
    archive = historical(history)
    inputs_data = inputs.inventory()["rows"]
    named_data = keys.inventory()["rows"]
    classes = fields.register()
    ext = pairs.public(go)
    out.mkdir(parents=True)
    clocks, panels, responses = {}, {}, {}
    def measure(name,func,counts="counts"):
        data = _observe(out,clocks,name,func)
        panels[name] = data[counts]
        responses[name] = data
        if "engine" in data:
            _check(data["engine"]==engine,"different observer engine")
        return data
    measure("routes",lambda b:routes.run("argument_sources",reverse=b,details=True),"totals")
    measure("inputs",lambda b:inputs.run(inputs_data,"public",reverse=b))
    measure("keys",lambda b:keys.run(named_data,"public",reverse=b))
    measure("fields",lambda b:fields.replay(classes,"public",reverse=b))
    measure("go",lambda b:pairs.run(pairs.hand(),"public",reverse=b))
    measure("upstream",lambda b:pairs.run(ext["questions"],"public",root=go,reverse=b))
    shape = measure("slots",lambda b:slots.measure(reverse=b),"grades")
    panels["requirements"] = shape["comparison"]
    guarded = measure("arity",lambda b:arity.measure(reverse=b),"grades")
    panels["arityComparison"] = arity.compare(archive["arity"]["baseline"],guarded)
    if engine==registration()["frozen"]["engine"]:
        comparison(responses,archive)
    records = _observe(out,clocks,"overloads",lambda b:overload_trial.run(reverse=b))
    panels["overloads"] = records["score"]["totals"]
    if engine==registration()["frozen"]["engine"]:
        _check(records==overload_trial.history("candidate"),"changed overload response")
    panels["examples"] = _sample(out)
    _check(pairs.public(go)==ext and engine_digest()==engine,"changed during measurement")
    packet = dict(schema=1,engineSha256=engine,lock=LOCK,panels=panels,
                  evidence={f.name:_sha(f.read_bytes()) for f in sorted(out.iterdir())})
    _write(out,"measurements",clocks)
    _write(out,"summary",packet)
    return packet


def projection_pair(group,before,after):
    """Grade each arm alone and reconcile two revisions beyond the registered baseline."""
    from . import restriction_oracle as oracle
    questions,labels = oracle.freeze(group)
    arms = [oracle._score(questions,labels,p) for p in (before,after)]
    _check(all(not r["extras"] for r in arms) and
           all(set(p["answers"])==questions.keys() for p in (before,after)),
           "different projection population")
    tally = Counter()
    details = {}
    for index,q in questions.items():
        a,b = [p["answers"][index] for p in (before,after)]
        old,new = [oracle._grade(q,labels[index],answer) for answer in (a,b)]
        decision = oracle._delta(old,new)
        tally[decision] += 1
        if a!=b:
            details[index] = dict(before=old[0],after=new[0],change=decision)
    return dict(engines=[r["engine"] for r in arms],digests=[r["responses"] for r in arms],
                counts=[r["counts"] for r in arms],changes=tally,details=details)


def numeric_changes(before,after):
    """Expose every change, keeping the prior, unmodified, partition rubric."""
    base,old = equivalent._read(before)
    head,new = equivalent._read(after)
    _check(old.keys()==new.keys() and base!=head,"inconsistent numeric inventory")
    headers,changes = {},{}
    for name in old:
        if old[name]==new[name]:
            continue
        if name in ("adapted-development.json","adapted-holdout.json"):
            continue
        left,fields_before = replay_compare._normalize(before,name,base)
        right,fields_after = replay_compare._normalize(after,name,head)
        _check(fields_before==fields_after and _json(left)==_json(right),"changed evidence "+name)
        headers[name] = fields_before
    for group,queries,ref in partitions.groups(partitions.registration()):
        key = "adapted-"+group
        name = key+".json"
        left,right = [_load(p/name) for p in (before,after)]
        for path,engine,values in ((before,base,left),(after,head,right)):
            _check(numeric.prior_score(queries,ref,values,engine)==_load(path/(key+"-score.json")),
                   "changed numeric scores")
        delta = []
        for q,a,b in zip(queries,left,right,strict=True):
            _check(a["id"]==b["id"]==q["id"],"misaligned partition response")
            if a!=b:
                delta.append(dict(id=q["id"],before=a,after=b))
        if delta:
            changes[name] = delta
        else:
            _check(old[name]==new[name],"unexplained representation change")
    return dict(before=base,after=head,headers=headers,changes=changes,unchanged=len(old)-len(changes))


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path,required=True)
    cli.add_argument("--go",type=Path,required=True)
    print(_json(run(**vars(cli.parse_args()))).decode().strip())
