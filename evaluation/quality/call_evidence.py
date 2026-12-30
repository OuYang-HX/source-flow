"""Frozen Java invocation trials and positional endpoints. No target execution."""
from __future__ import annotations

import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from . import dispatch_review as dr, endpoints, invocation_applicability as app, overload_trial as ot
from . import return_evidence as ret
from .replay import _check, _json, _write
from .structural import _save, _sha

ROOT = Path(__file__).resolve().parent
HISTORY = {ret:"5e477b320d32fb9e2cfdd1ae53cc8c09e2fbf501b3b5bce6fa6caf91e2c9195b",
           app:"89fbccc52cab1ea14af94fe100f1a96b549231ea9379b55245e18e5b890ad265"}


def _name(module):
    return module.__name__.split(".")[-1]


def checked(module, data, engine, reverse):
    answers = data["answers"]
    rows = ret.manifest() if module==ret else app.panel()
    expected = module.score(rows,answers)
    _check(set(answers)==set(expected["details"]) and data["engine"]==engine and
           data["manifest"]==module.MANIFEST and data["reverse"] is reverse and
           data["answerDigest"]==module.digest(answers) and
           not data["mutations" if module==ret else "changes"] and
           _json(expected)==_json(data["score" if module==ret else "scores"]),
           "changed trial evidence "+_name(module))
    return dict(answers=answers,score=expected,answerDigest=data["answerDigest"],manifest=module.MANIFEST)


def history(module):
    directory = ROOT/"results"/_name(module)
    raw = (directory/"history.json").read_bytes()
    _check(_sha(raw)==HISTORY[module],"changed Java history")
    header = json.loads(raw)
    _check(_sha(Path(module.__file__).read_text(encoding="utf-8").encode())==header["scoreSha256"]
           and header["manifest"]==module.MANIFEST,"changed Java registration")
    results = {}
    for arm in ("baseline","candidate"):
        for reverse in (False,True):
            file = arm+("-reverse" if reverse else "-forward")+".json.gz"
            packet = header["measurements"][file]
            saved = (directory/file).read_bytes()
            _check(_sha(saved)==packet["compressedSha256"],"changed Java archive")
            raw = gzip.decompress(saved)
            _check(_sha(raw)==packet["rawSha256"] and len(raw)==packet["bytes"],"changed Java measurement")
            record = checked(module,json.loads(raw),header[arm],reverse)
            _check(record["answerDigest"]==packet["answerDigest"] and
                   record["score"]["totals"]==header[arm+"Totals"],"changed first grades")
            if reverse:
                _check(results[arm]==record,"directional difference in archive")
            results[arm] = record
    return header,results


def _measure(module,engine,clocks):
    name = _name(module)
    data = None
    clocks[name] = []
    for backward in (False,True):
        raw = (ret.evaluate(ret.manifest(),engine,reverse=backward)
               if module==ret else app.run(engine,reverse=backward))
        clocks[name].append(raw["ns"])
        record = checked(module,raw,engine,backward)
        _check(data is None or data==record,"unstable Java observation order")
        data = record
    return data


def dispatch(engine):
    """Compare to the first release and the last frozen intermediate arm."""
    from jstring import Inspector

    past = dr.history()
    _check(past==json.loads((dr.RESULTS/"history.json").read_bytes()),"changed dispatch history")
    rows,summary,clocks = dr.panel(),None,[]
    for reverse in (False,True):
        replies = {q["tag"]:dr._snapshot(Inspector,q,reverse) for q in (reversed(rows) if reverse else rows)}
        score,grades = dr.score(replies)
        clocks.append({k:score.pop(k) for k in ("firstNs","repeatNs")})
        record = dict(manifest=dr.MANIFEST,answers=dr._projection(replies),score=score,grades=grades)
        _check(not score["changes"] and (summary is None or summary==record),"unstable dispatch results")
        summary = record
    _check(engine_digest()==engine,"different dispatch engine")
    first = dr._projection(dr._load(dr.RESULTS/"pathsrelease-forward.json.gz"))
    _check(all(first[k]["extras"]==v["extras"] for k,v in summary["answers"].items()),
           "changed companion state reports")
    summary["comparisons"] = {label:dict(Counter(past["details"][k][i]+" -> "+v
                              for k,v in summary["grades"].items()))
                              for i,label in enumerate(dr.ENGINES)}
    return summary,clocks


def build(out, *, direct_only=False):
    """Generate deterministic evidence plus separate clock observations for each mode."""
    out.mkdir(parents=True)
    clocks,panels = {},{}
    engine = engine_digest()
    for module in HISTORY:
        previous,_ = history(module)
        current = _measure(module,engine,clocks)
        name = _name(module)
        _save(out,name,current)
        panels[name] = dict(baseline=previous["baselineTotals"],first=previous["candidateTotals"],
                            current=current["score"]["totals"])
    first = ot.history("candidate")
    new = ot.run()
    _check(ot.run(reverse=True)==new,"unstable overload results")
    changes,_ = ot._paired(ot._panel()[0],first,new)
    panels["overload"] = dict(before=first["score"]["totals"],current=new["score"]["totals"],changes=changes)
    _save(out,"overload",new)
    result,clocks["dispatch"] = dispatch(engine)
    _save(out,"dispatch",result)
    panels["dispatch"] = dict(result["score"],changesByEngine=result["comparisons"])
    if not direct_only:
        questions = endpoints.registration()
        before,earlier = endpoints.initial(questions)
        panels["initial"] = earlier
        for mode,option in (("default",False),("literal",True)):
            legacy = endpoints.legacy(option)
            _save(out,"legacy-"+mode,legacy)
            name = "endpoint-"+mode
            pair = []
            clocks[name] = []
            for reverse in (False,True):
                start = perf_counter_ns()
                pair.append(endpoints.run(questions,before,option,reverse))
                clocks[name].append(perf_counter_ns()-start)
            cold,warm = pair
            _check(cold["responseDigest"]==warm["responseDigest"] and
                   cold["score"]==warm["score"] and not cold["score"]["summary"]["unstable"],
                   "unstable path report after alternate query")
            # Priming a different query can populate more lazy unit caches.
            # Include both counts. Compare facts and bound violations on both runs.
            cold["primedResources"] = {k:v["resources"] for k,v in warm["rows"].items()}
            _save(out,name,cold)
            panels[name] = dict(changed=cold["changed"],legacy=legacy["totals"],
                                score=cold["score"]["summary"],responseDigest=cold["responseDigest"])
    _check(engine==engine_digest(),"engine changed during measurement")
    result = dict(schema=1,engineSha256=engine,panels=panels,
                  evidence={p.name:_sha(p.read_bytes()) for p in sorted(out.iterdir())})
    _write(out,"summary",result)
    _write(out,"measurements",clocks)
    return result


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--direct-only",action="store_true",help="Skip the additional endpoint policy.")
    print(_json(build(**vars(parser.parse_args()))["panels"]).decode().strip())
