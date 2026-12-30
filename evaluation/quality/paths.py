"""Replay bounded source, declaration and transfer panels, keeping first answers separate."""
from __future__ import annotations

import argparse
from collections import Counter
import gzip
import json
import os
from pathlib import Path
import shutil
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest, protocol
from . import (classroom_positions as anchors, component_roles as roles, copy_policy, destructor_dispatch,
               doc_bindings, local_slots, local_uses, native_sources as native, path_examples as examples,
               projection_names, serialization_methods, switch_nested, switch_routes, switch_trial, uses_trial)
from .replay import _check, _json, _write
from .structural import _save, _sha

ROOT = Path(__file__).resolve().parent
FROZEN = ROOT/"results"/"paths"
LOCK = "79d533cac91c31f1d4a2692ee759cfb8c7fcfa469e34ea70d0d6f1889f01c783"


def registration():
    data = (ROOT/"paths_lock.json").read_bytes()
    _check(_sha(data)==LOCK,"changed registration")
    lock = json.loads(data)
    ref = lock["frozen"]
    _check(lock["identity"]==_sha(_json(ref)) and ref["protocol"]==protocol()
           and ref["examples"]==examples.manifest(), "changed declaration questions or replay")
    for key,value in ref["files"].items():
        _check(_sha((ROOT/(key+".py")).read_text(encoding="utf-8").encode())==value,
               "changed measurement script "+key)
    return lock


def historical(folder=FROZEN):
    lock = registration()
    _check(_sha((folder/"native_sources_holdout.json").read_bytes())==lock["frozen"]["holdout"],
           "changed source paths")
    data = (folder/"observations.json.gz").read_bytes()
    _check(_sha(data)==lock["archive"],"different original observations")
    raw = gzip.decompress(data)
    _check(_sha(raw)==lock["unpacked"],"changed unpacked history")
    archive,offset = {},0
    for seq in lock["first"]:
        key = seq["name"]
        end = offset+seq["bytes"]
        packet = raw[offset:end]
        _check(key not in archive and _sha(packet)==seq["sha256"],"invalid original observation")
        archive[key] = json.loads(packet)
        offset = end
    _check(offset==len(raw),"unregistered historical data")
    return archive


def _normalize(data,times):
    # Keep each response and grade. Remove only clocks and execution order.
    result = data.copy()
    result.pop("reverse",None)
    for key in ("coldNs","repeatNs","updatedNs"):
        if key in result:
            times[key] = result.pop(key)
    return result


def _direct(record):
    summary = record["direct"]
    result = summary["metrics"]["overall"]
    return dict(combined=result["combined"],raw=result["baseline"],
                strictLines=summary["counts"]["startHits"],
                overlappingLines=summary["counts"]["extentHits"])


def _projection(data,direction,timer):
    answer = projection_names.run(data,reverse=direction)
    for part in ("examples","official"):
        timer[part] = {}
        answer[part] = _normalize(answer[part], timer[part])
    return answer


def run(out,fixtures,sql,archive,*,folder=FROZEN,executable=None):
    engine = engine_digest()
    lock = registration()
    previous = historical(folder)
    exe = shutil.which(executable or os.environ.get("AST_GREP","ast-grep"))
    _check(exe, "ast-grep missing")
    out.mkdir(parents=True)
    timings, panels = {},{}
    def record(name,func):
        responses = []
        group = timings[name] = []
        for reverse in (False,True):
            times = {}
            tick = perf_counter_ns()
            data = func(reverse,times)
            times["wallNs"] = perf_counter_ns()-tick
            group.append(times)
            responses.append(_normalize(data,times))
        _check(_json(responses[0])==_json(responses[1]),"changed answer with order "+name)
        return _save(out,name,responses[0])

    for module,name,reference in (
        (local_uses,"local-uses","final"),(switch_routes,"switch-routes","final"),
        (switch_nested,"switch-nested","final"),(doc_bindings,"doc-bindings","final"),
        (serialization_methods,"serialization-methods","first"),
        (destructor_dispatch,"destructor-dispatch","first")):
        panel = module.register()
        prior = {}
        if module in (local_uses,switch_routes,switch_nested):
            prior["prior"] = previous[name+"/baseline"]
        answer = record(name,lambda rev,t:module.replay(panel,"public",reverse=rev,**prior))
        errors = sorted(key for key,r in answer["cases"].items() if not r["ok"])
        panels[name] = dict(counts=answer["counts"],errors=errors,initial=previous[name+"/first"]["counts"],
                            sameAsReviewed=answer==previous[name+"/"+reference])
    panel = local_slots.register()
    baseline = previous["local-slots/old"]
    _check(_json(panel["inventory"])==_json(baseline["inventory"]),"different local slot panel")
    slots = record("local-slots",lambda rev,t:local_slots.replay(panel,"public",reverse=rev))
    panels["local-slots"] = local_slots.score(panel,slots,baseline["answers"])

    for cohort,path in (("dev",None),("holdout",folder/"native_sources_holdout.json")):
        inventory = native.inventory(path)
        for key in native.FACTS:
            name = "native-"+cohort+"-"+key
            result = record(name,lambda rev,t:native.measure(inventory,key,reverse=rev))
            old = previous["native-sources/"+("old-" if cohort=="dev" else "held-baseline-")+key]
            _check(result["engine"]==engine and result["inventory"]==old["inventory"],"different native panel")
            panels[name] = dict(counts=result["counts"],totals=result["totals"],support=result["support"],
                                old={k:old[k] for k in ("counts","totals","support")})
    copies = record("copy-policy",lambda rev,t:copy_policy.run(reverse=rev))
    panels["copy-policy"] = dict(totals=copies["totals"],expected=copies["expected"],
                                 sameAsFirst=copies==previous["copy-policy/first"])
    panels["upstream-copy"] = copy_policy.external(fixtures/"cpp")
    data = projection_names.inventory(sql)
    projected = record("projections",lambda rev,t:_projection(data,rev,t))
    panels["projections"] = {part:projected[part]["grades"] for part in ("examples","official")}

    inventory = roles.inventory()
    def component_query(rev,t):
        result = roles.run(inventory,engine,reverse=rev)
        t.update({k:result[k] for k in ("coldNs","repeatNs","updatedNs")})
        t["shiftedEdits"] = result["evidenceDigest"]
        _check(not result["failures"],"component edit mismatch")
        return {k:v["answer"] for k,v in result["evidence"].items()}
    components = record("components",component_query)
    _check(roles._digest(components)==previous["component-roles/first"]["digest"],
           "changed component responses")
    questions,_ = examples.freeze()
    population,_ = examples.population(questions)
    (out/"anchors.yml").write_bytes(anchors.render(examples.SELECTORS))
    hits = _save(out,"anchors",anchors.collect(population,examples.SELECTORS))
    results = record("examples",lambda rev,t:examples.observe(questions,reverse=rev))
    _,panels["examples"] = examples.tally(results,hits,components)

    actual = record("switch-trial",lambda rev,t:switch_trial.run(archive,exe,candidate=True,reverse=rev))
    first = previous["switch-trial/new"]
    _check(actual["panel"]==first["panel"] and actual["rule"]==first["rule"]
           and actual["engine"]==engine, "changed teaching switch trial")
    panels["switch-trial"] = {name:_direct(data) for name,data in actual["summary"].items()}
    panels["switch-trial"]["first"] = _direct(first["summary"]["routes"])
    panel = uses_trial.register(archive,exe,fixtures/"java")
    _check(uses_trial.encode(panel[0])==uses_trial.encode(previous["uses-trial/lock"]),
           "changed local use trial")
    def uses(rev,t):
        answer,times = uses_trial.predict(panel[1],reverse=rev)
        t["trial"] = times
        return answer
    raw = record("uses-trial",uses)
    _check(raw["engine"]==engine,"different local use engine")
    result = _save(out,"uses-trial-score",uses_trial.score(panel,raw))
    panels["uses-trial"] = result["byFact"]
    _check(projection_names.inventory(sql)==data and engine_digest()==engine,"changed during measurement")
    packet = dict(schema=1,engineSha256=engine,lock=LOCK,panels=panels,
                  evidence={f.name:_sha(f.read_bytes()) for f in sorted(out.iterdir())})
    _write(out,"measurements",timings)
    _write(out,"summary",packet)
    return packet


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for key in ("out","fixtures","sql","archive"):
        cli.add_argument("--"+key,type=Path,required=True)
    cli.add_argument("--ast-grep",dest="executable")
    print(_json(run(**vars(cli.parse_args()))["panels"]).decode().strip())
