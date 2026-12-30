"""Recreate the published declaration and arithmetic observations from source.

The three independent splits are now public regression panels. First
measurements and the original scoring, including misses, remain separate
from any later revision to the engine.
"""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from jstring import Inspector
from evaluation.cwe.replay import engine_digest, protocol
from . import (allocation_oracle as alloc, bounds_oracle as bounds, classroom_positions,
               coercion_examples as co, finite_influence, go_updates, interval_images,
               invocation_order, native_updates, number_bits, partition_oracle, partitions,
               scope_oracle as scope)
from .replay import _check, _json, _write
from .structural import _save, _sha

LOCK = "1f7287cc4409e9eba45563384c3fbf742c8583b204bf824844f51639e38e9f47"


def registration():
    root = Path(__file__).parent
    raw = (root/"numeric_lock.json").read_bytes()
    _check(_sha(raw) == LOCK, "changed numeric registration")
    lock = json.loads(raw)
    reg = lock["frozen"]
    _check(_sha(_json(reg)) == lock["registration"] and reg["protocol"] == protocol(),
           "changed engine registration")
    checks = dict(reg["files"], coercion_examples=lock["supplementaryLocks"]["coercion"])
    for name, digest in checks.items():
        _check(_sha((root/(name+".py")).read_text(encoding="utf-8").encode()) == digest,
               "changed assessment module "+name)
    _check(co.manifest()==lock["coercion"] and alloc._digest(dict(seed=lock["draw"]))==
           lock["allocation"]["draw"] and lock["bounds"]==bounds.FROZEN,
           "changed draw or population")
    return lock


def groups(lock):
    pieces = scope.freeze()
    library = alloc._register(alloc._inventory(), lock["draw"])
    for name in ("development", "holdout"):
        inputs, labels = pieces[name]
        _check(scope.inventory(inputs, labels)==lock["scope"][name], "changed lexical questions")
        questions, truth = map(list,zip(*sorted(library[name],key=lambda item:item[0]["id"]),strict=True))
        ref = dict(questions=alloc._digest(questions),labels=truth)
        manifest = dict(questions=ref["questions"],labels=alloc._digest(ref),denominator=alloc._denominator(truth))
        _check(manifest==lock["allocation"]["splits"][name],"changed allocation questions")
        yield name, (inputs, labels), (questions,ref)


def _blind(folder, lock, times):
    panels = {}
    for name, (inputs,labels), (queries,reference) in groups(lock):
        fwd, rev = {}, {}
        x = scope.predict(inputs,"scoped_symbols",times=fwd)
        y = scope.predict(inputs,"scoped_symbols",times=rev,reverse=True)
        times["scope-"+name] = [fwd,rev]
        _check(x==y,"lexical order")
        score = scope.score(inputs,labels,_save(folder,"scope-"+name,x))
        _save(folder,"scope-"+name+"-score",score)
        panels["scope-"+name] = {k:score[k] for k in ("totals","completeFamilies","unstable")}

        x, fwd = alloc.run(queries,"allocation_contexts")
        y, rev = alloc.run(queries,"allocation_contexts",reverse=True)
        times["allocation-"+name] = [fwd,rev]
        _check(x==y and x["engine"]==engine_digest(), "inconsistent allocation observation")
        for row in x["rows"]:
            _check(row.pop("repeat")==row["first"],"unstable allocation answer")
        compact = _save(folder,"allocation-"+name,x)
        for row in compact["rows"]:
            row["repeat"] = row["first"]
        score = alloc.score(reference,compact)
        _save(folder,"allocation-"+name+"-score",score)
        panels["allocation-"+name] = {k:score[k] for k in ("totals","modes","chains","unstable")}

    for name in bounds.FROZEN:
        key = "bounds-"+name
        data = bounds.inventory(name)
        raw = [bounds.measure(data,bounds.NEW,engine_digest(),reverse=i) for i in (False,True)]
        times[key] = [{k:row.pop(k) for k in ("coldNs","repeatNs")} for row in raw]
        _check(dict(raw[0],reverse=True)==raw[1],"inconsistent integer observations")
        saved = _save(folder,key,raw[0])
        score = bounds.score(data,saved)
        _save(folder,key+"-score",score)
        panels[key] = {k:score[k] for k in ("count","useful","grades","extras")}
    return panels


def adapted(queries, *, reverse=False):
    """Score a state/constraint pair with the previous oracle as a regression.

    Only translate the fact keys. The old state answer is unchanged.
    Store the real request and both real reports, before adapting them.
    """
    data = []
    for q in reversed(queries) if reverse else queries:
        view = Inspector({q["file"]:q["source"]})
        def ask():
            return view.at(q["file"],**q["byteOffset"],facts="partition_state,inferred_constraints")
        first = ask()
        _check(ask()==first,"changed repeated response")
        data.append(dict(id=q["id"],first=first))
    return data[::-1] if reverse else data


def prior_score(queries, ref, data, engine):
    rows = []
    for q, row in zip(queries,data,strict=True):
        _check(row["id"]==q["id"],"changed observation identity")
        first = row["first"]
        values = first["facts"]
        _check(set(values)=={"partition_state","inferred_constraints"},"changed adapted response")
        old = dict(first,facts=dict(partition_state=values["partition_state"],
                                    partition_constraints=values["inferred_constraints"]))
        rows.append(dict(id=q["id"],first=old,repeat=old))
    packet = dict(engine=engine,facts="partition_state,partition_constraints",
                  questions=partition_oracle.digest(queries),rows=rows)
    return partition_oracle.score(ref,packet)


def _go_public(q):
    """Some malformed typed contracts cannot be expressed as ordinary JSON."""
    view = Inspector(q["sources"])
    if q["inputs"] is None:
        return view.at(q["file"],**q["selection"],facts="go_updates")["facts"]["go_updates"]
    if q["policy"]!="ordinary":
        return None
    result = view.assess(q["file"],**q["selection"],fact="go_updates",contract=dict(inputs=q["inputs"]))
    return result["facts"]["go_updates"]


def _additional(folder,times):
    result = {}
    for name,queries,ref in partitions.groups(partitions.registration()):
        values = adapted(queries)
        _check(values==adapted(queries,reverse=True),"changed order of prior responses")
        rows = _save(folder,"adapted-"+name,values)
        scores = prior_score(queries,ref,rows,engine_digest())
        _save(folder,"adapted-"+name+"-score",scores)
        result["adapted-"+name] = scores["totals"]

    for name,component,mode in (("invocation",invocation_order,()),("native",native_updates,("public",))):
        packet = component.run(*mode)
        _check(_json(packet)==_json(component.run(*mode,reverse=True)),"inconsistent "+name)
        if name == "native":
            _check(packet==component.run("typed"),"native public/typed disagreement")
        result[name] = _save(folder,name,packet)["totals"]
    table = finite_influence.register()
    first = finite_influence.replay(table,"public")
    _check(first==finite_influence.replay(table,"public",reverse=True),"unstable influence")
    result["influence"] = _save(folder,"influence",first)["counts"]

    q,y = go_updates.freeze()
    one, fwd = go_updates.observe(q)
    two, rev = go_updates.observe(q,reverse=True)
    times["go"] = [fwd,rev]
    _check(one==two and one["engine"]==engine_digest(),"inconsistent Go results")
    index = {item["id"]:item for item in q}
    checks = Counter()
    for row in one["rows"]:
        _check(row["fact"]==row.pop("repeat"),"changed Go response")
        try:
            public = _go_public(index[row["id"]])
        except ValueError as exc:
            # The JSON front end rejects malformed decimals before it
            # calls the typed Go analyzer. Both must withhold an answer.
            _check(str(exc) in {"expected a canonical decimal string","expected an ordered interval"}
                   and row["fact"].get("complete") is False and bool(row["fact"].get("reasons")),
                   "unexpected Go contract rejection")
            checks["rejected/"+str(exc)] += 1
            continue
        if public is None:
            checks["typed-only"] += 1
        else:
            _check(public==row["fact"],"Go public/typed disagreement")
            checks["public"] += 1
    stored = _save(folder,"go",one)
    for row in stored["rows"]:
        row["repeat"] = row["fact"]
    grade = _save(folder,"go-score",go_updates.score(y,stored))
    result["go"] = dict(interfaces=checks,outcomes=grade["outcomes"])

    a,b = number_bits.measure(),number_bits.measure(reverse=True)
    times["numbers"] = [r.pop("timesMs") for r in (a,b)]
    _check(_json(dict(a,reverse=True))==_json(b) and a["engineSha256"]==engine_digest(),"number order")
    numbers = _save(folder,"numbers",a)
    result["numbers"] = {k:numbers[k] for k in ("grades","detail","historyGrades","unchanged","equivalent")}
    return result


def _images(out,times):
    stats = {}
    with TemporaryDirectory() as d:
        for suite in ("java","toy"):
            root = Path(d)/suite
            rows = root.with_suffix(".jsonl")
            with rows.open("xb") as sink:
                interval_images._register(suite,sink)
            with redirect_stdout(io.StringIO()):
                interval_images.replay(suite,rows,root)
            saved = _save(out,"images-"+suite,json.loads((root/"report.json").read_bytes()))
            stats[suite] = {k:v["outcomes"] for k,v in saved["batches"].items()}
            times["images-"+suite] = json.loads((root/"process-ns.json").read_bytes())
    return stats


def _examples(out):
    queries,labels = co.freeze()
    population = co.population(queries)
    rules = co.SELECTORS
    hits = _save(out,"positions",classroom_positions.collect(population,rules))
    (out/"positions.yml").write_bytes(classroom_positions.render(rules))
    stats,reached = classroom_positions.account(population,rules,hits)
    replies = co.predict(queries)
    _check(replies==co.predict(queries,reverse=True),"changed coercion order")
    answers = _save(out,"examples",replies)
    grades = Counter()
    for q,y,r in zip(queries,labels,answers,strict=True):
        grade,_ = co.grade(q,y,r)
        grades[grade if source_key(q) in reached else "missing-anchor"] += 1
    return dict(positions=stats,grades=grades)


def source_key(q):
    return _sha(_json([q["file"].rsplit(".",1)[1],q["source"]]))


def run(out):
    lock, engine = registration(),engine_digest()
    _check(not out.exists(),"use a fresh output directory")
    out.mkdir(parents=True)
    started,times = perf_counter_ns(),{}
    panels = _blind(out,lock,times)
    panels.update(_additional(out,times))
    panels["images"] = _images(out,times)
    panels["examples"] = _examples(out)
    times["totalNs"] = perf_counter_ns()-started
    _check(registration()==lock and engine==engine_digest(),"changed during measurement")
    report = dict(schema=1,engineSha256=engine,lock=LOCK,panels=panels,
                  evidence={p.name:_sha(p.read_bytes()) for p in sorted(out.iterdir())})
    _write(out,"measurements",times)
    _write(out,"summary",report)
    return report


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path,required=True)
    print(_json(run(**vars(cli.parse_args()))).decode().strip())
