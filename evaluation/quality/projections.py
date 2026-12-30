"""Audit public queries against typed observations. Never load code from an archive."""
from __future__ import annotations

import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import tarfile
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from jstring import Inspector
from . import (finite, guard_effects, object_relations, query_outline, receiver_sanity as sanity,
               receiver_transfer as rt, shared_exercises, status_exercises, type_exercises,
               type_partitions)
from .replay import _check, _json, _write
from .structural import _save, _sha

RESULTS = finite.ROOT/"results"
FROZEN = RESULTS/"projections"
GROUPS = {"status":status_exercises,"shared":shared_exercises,"types":type_exercises}
SOURCES = {
    "guard_effects":(guard_effects,"second","fa9ef9a0fef6060b1be44a85ddb4fbbd2223f1481af7754bf5bc69f649ce339c"),
    "object_relations":(object_relations,"first","b422c5abe38918a39efb055cbec84d78bda0cc1525422919c1aceee775fbb672"),
    "type_partitions":(type_partitions,"first","bab6f28dfe30af18a1cef3a6c4867f46803fad45cd103dcc6ad968560a8c0431"),
}


def history(key):
    module,arm,identity = SOURCES[key]
    path = RESULTS/key/(key.replace("_","-")+".tar.gz")
    _check(_sha(path.read_bytes())==identity,"different original archive "+key)
    with tarfile.open(path,"r:gz") as bundle:
        def record(name):
            return json.load(bundle.extractfile(name+".json"))
        frozen = record("protocols/ledger")
        _check(_json(frozen)==_json(module.cases()),"different problem set "+key)
        def unpack(version):
            packet = record("evidence/"+version)
            if key=="type_partitions":
                return {i:q["candidate"] for i,q in packet["answers"].items()}
            if key=="object_relations":
                return {i:q["candidate"]["answer"] for i,q in packet["records"].items()}
            return {i:q["new"] for i,q in packet["records"].items()}
        raw = unpack(arm)
        _check(_json(raw)==_json(unpack(arm+"_reverse")),"different initial query order")
    return frozen,raw


def _probe(view,key,q):
    file = q["file"]
    if q["options"] or q.get("mode") in {"wrong-file","foreign"}:
        return dict(mode="typed-only")
    if key=="type_partitions":
        span = q["function"]["byteOffset"]
        if q["mode"]=="absent":
            result = view.at(file,**span,facts=key)
        else:
            contract = dict(axes=q["axes"])
            if q["accepted"] is not None:
                contract["accepted"] = q["accepted"]
            try:
                result = view.assess(file,**span,fact=key,contract=contract)
            except ValueError as exc:
                return dict(mode="rejected",reason=str(exc))
    elif key=="guard_effects":
        result = view.at(file,**q["selection"]["byteOffset"],facts=key)
    else:
        result = view.at(file,*q["selection"],facts=key)
    return dict(mode="measured",answer=result["facts"][key])


def _bridge(key,questions,reverse):
    module = SOURCES[key][0]
    rows = {}
    for q in (questions[::-1] if reverse else questions):
        label = q.get("id",q.get("key"))
        _check(label and label not in rows,"duplicate query label")
        view = Inspector({q["file"]:q.get("source",q.get("text"))})
        def ask():
            return guard_effects.typed(view,q) if key=="guard_effects" else module.candidate(view,q)
        if reverse:
            public,typed = _probe(view,key,q),ask()
        else:
            typed,public = ask(),_probe(view,key,q)
        _check(_json(typed)==_json(ask()) and public==_probe(view,key,q),"unstable repeated response")
        rows[label] = dict(typed=typed,public=public)
    return rows


def contrast(key,rows):
    module = SOURCES[key][0]
    qs,earlier = history(key)
    _check(rows.keys()==earlier.keys() and len(rows)==len(qs),"missing result "+key)
    counts,issues = Counter(),{}
    for q in qs:
        label = q.get("id",q.get("key"))
        pair = rows[label]
        typed = pair["typed"]
        outcome = module.score(q,typed)
        correct = outcome in {"exact","refused"} if key=="object_relations" else not outcome
        same = _json(typed)==_json(earlier[label])
        counts["typedCorrect" if correct else "typedFailed"] += 1
        counts["unchanged" if same else "changed"] += 1
        result = pair["public"]
        status = result["mode"]
        if status=="measured":
            status = "same" if _json(result["answer"])==_json(typed) else "different"
        counts[status] += 1
        if not correct or not same or status!="same":
            issues[label] = dict(grade=outcome,public=status,sameTyped=same)
    return dict(counts=counts,details=issues)


def outline(raw):
    old = json.loads(gzip.decompress((RESULTS/"query_outline"/"outline-forward.json.gz").read_bytes()))
    changes = {}
    for k,v in raw.items():
        a = old["answers"][k]["facts"]["query_outline"]
        b = v["facts"]["query_outline"]
        if a!=b:
            changes[k] = [a["reasons"],b["reasons"]]
            _check(not a["complete"] and not b["complete"],"different SQL conclusion")
    _check(old["answers"].keys()==raw.keys(),"changed SQL population")
    score = query_outline.score("query_outline",raw)
    return dict(counts=score["counts"],changes=changes,score=score)


def _outline(reverse):
    packet = query_outline.observe(query_outline.freeze()[0],"query_outline",reverse)
    _check(not packet["changes"],"unstable query outline")
    return packet["answers"]


def transitions(a,b,field="outcome"):
    _check(a.keys()==b.keys(),"different receiver trial")
    rows = {k:dict(before=v[field],after=b[k][field]) for k,v in a.items()}
    return dict(counts=Counter(v["before"]+" to "+v["after"] for v in rows.values()),
                changes={k:v for k,v in rows.items() if v["before"]!=v["after"]})


def receiver_summary(answers,module=rt):
    result = module.score(module.panel(),answers)
    _check(result["details"].keys()==answers.keys(),"different receiver population")
    comparisons = {}
    for arm in ("baseline","candidate"):
        old = module.rescore(RESULTS/module.__name__.split(".")[-1]/"answers"/(arm+"-forward.json.gz"))
        comparisons[arm] = transitions(old["scores"]["details"],result["details"],
                                       "outcome" if module is rt else "status")
    return dict(score=result,comparisons=comparisons,identity=module.digest(answers))


def _receivers(module,engine,reverse):
    record = module.measure(engine,reverse)
    _check(not record["changes"],"unstable call position")
    return record["answers"]


def classroom(module,times,key):
    qs,_ = module.freeze()
    start = perf_counter_ns()
    hits = module.collect(module.population(qs))
    times[key+"-transport"] = perf_counter_ns()-start
    replies = finite._stable(key,lambda reverse:module.observe(qs,reverse=reverse),times)
    cells,report = module.tally(replies,hits)
    return dict(manifest=module.manifest(),hits=hits,answers=replies,cells=cells,report=report)


def project(name,packet):
    module = GROUPS[name]
    _check(_json(packet["manifest"])==_json(module.manifest()),"changed manifest "+name)
    cells,report = module.tally(packet["answers"],packet["hits"])
    _check(_json(cells)==_json(packet["cells"]) and _json(report)==_json(packet["report"]),
           "different classroom grade "+name)
    _check(all(row["negativeRetained"]==row["negative"] and row["positiveMissed"]==0 for row in cells),
           "changed review policy")
    return cells,dict(cells=len(cells),grades=report["grades"],transport=report["transport"]["totals"])


def build(out):
    out.mkdir(parents=True)
    times,panels,engine = {},{},engine_digest()
    for key in SOURCES:
        questions,_ = history(key)
        data = finite._stable(key,lambda rev:_bridge(key,questions,rev),times)
        assessment = contrast(key,data)
        _save(out,key,dict(rows=data,assessment=assessment))
        panels[key] = assessment["counts"]
    data = finite._stable("outline",_outline,times)
    assessment = outline(data)
    _save(out,"outline",dict(rows=data,assessment=assessment))
    panels["outline"] = dict(assessment["counts"],changedReasons=len(assessment["changes"]))
    for key,module in (("receivers",rt),("sanity",sanity)):
        data = finite._stable(key,lambda rev:_receivers(module,engine,rev),times)
        assessment = receiver_summary(data,module)
        _save(out,key,dict(rows=data,assessment=assessment))
        panels[key] = assessment["score"]["totals"]
    for key,module in GROUPS.items():
        packet = _save(out,key,classroom(module,times,key))
        _,panels[key] = project(key,packet)
    _check(engine==engine_digest(),"engine changed")
    summary = dict(schema=1,engineSha256=engine,panels=panels,
                   evidence={p.name:_sha(p.read_bytes()) for p in sorted(out.iterdir())})
    _write(out,"summary",summary)
    _write(out,"measurements",times)
    return summary


def records():
    """Read the nine frozen observation files from their packed byte streams."""
    info = json.loads((FROZEN/"verification30.json").read_bytes())
    summary = json.loads((FROZEN/"summary.json").read_bytes())
    payload = gzip.decompress((FROZEN/"observations.json.gz").read_bytes())
    offset,rows = 0,{}
    for filename,(size,digest) in sorted(info["records"].items()):
        part = payload[offset:offset+size]
        _check(0<len(part)==size and filename.endswith(".json") and
               _sha(part)==digest==summary["evidence"][filename],"damaged projection "+filename)
        rows[filename[:-5]] = json.loads(part)
        offset += size
    _check(offset==len(payload) and info["records"].keys()==summary["evidence"].keys()
           and rows.keys()==summary["panels"].keys(),"different projection archive")
    return rows


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path,required=True)
    print(_json(build(cli.parse_args().out)["panels"]).decode().strip())
