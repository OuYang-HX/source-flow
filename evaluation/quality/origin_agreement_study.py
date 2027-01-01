"""Compare spelling-origin agreement and the original choice policy on one scan."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from jstring.review_context import context_json
from . import (argument_selector, atlas, branch_probe, measure_study, native_ribbons_fixed_study as fixed,
               origin_agreement_cases as cards, question_panel as panel)
from .replay import _check
from .scaling import HERE,digest,read

ROOT = HERE / "results" / "origin_agreement"
FACT = "argument_sources"
BASE = dict(selection="argument", boundary="snapshot", returns="locals", operators="eager",
            resolution="direct-names", callerIndex="by-name")
MODES = {"argument-inputs":BASE,"argument-agreement":dict(BASE,agreement="expressions")}


def tasks():
    rows = {c["id"]:dict(c,fact=FACT) for c in cards.cases()}
    _check(len(rows)==160,"different inventory")
    return rows


def register():
    paths = [Path(__file__),*(Path(m.__file__) for m in (cards,fixed,argument_selector,panel,measure_study))]
    rows = tasks()
    return dict(scripts={p.name:digest(p) for p in paths},cases=atlas._hash(rows),options=MODES,
                rule=sha256(fixed.selector(rows)).hexdigest())


def capture(folder):
    rows = tasks()
    start = perf_counter_ns()
    hits = argument_selector.locate(rows,fixed.selector(rows))
    times = Counter(locate=perf_counter_ns()-start)
    _, seen = panel.account(rows,hits)
    results = {}
    for i,(k,c) in enumerate(rows.items()):
        if k not in seen:
            continue
        out = results[k] = {}
        for mode in (list(MODES) if i%2 else reversed(MODES)):
            data = dict(c,options=MODES[mode])
            start = perf_counter_ns()
            report = panel._review(data, panel.position(c))
            mid = perf_counter_ns()
            page = context_json(report,queue=mode)
            times[mode+"Page"] += perf_counter_ns()-mid
            times[mode] += mid-start
            out[mode] = dict(report=report, plain=len(context_json(report)),size=len(page),
                             queue=json.loads(page)["queue"])
    packet=dict(hits=hits,answers=results)
    scores = score(packet)
    folder.mkdir(parents=True,exist_ok=False)
    (folder/"calls.yml").write_bytes(fixed.selector(rows))
    atlas._save(folder/"checks.json",dict(registration=register(),engine=engine_digest(),timesNs=times,
        raw=branch_probe.save(folder/"replies.json.gz",packet),scores=atlas._hash(scores)))


def score(packet):
    rows=tasks()
    scan,seen=panel.account(rows,packet["hits"])
    _check(packet["answers"].keys()==seen,"missing or extra decisions")
    def grade(k,c):
        count = Counter(inputs=1,missing=int(k not in seen))
        regular = c["group"]=="regular"
        count["regular" if regular else "guards"] += 1
        kept, old = False,False
        if k in seen:
            before,old,prior = panel.check_page(packet["answers"][k]["argument-inputs"],c,"argument-inputs")
            after,kept,now = panel.check_page(packet["answers"][k]["argument-agreement"],c,"argument-agreement")
            if "agreement" in after:
                graph = dict(after)
                entry = graph.pop("agreement")
                graph["assumptions"] = graph["assumptions"][:-1]
                _check(graph==before,"different source witnesses")
                label=entry["comparison"]
            else:
                _check(after==before and not before["complete"],"incomplete evidence")
                label="unknown"
            count.update(oldBytes=prior["queueBytes"],bytes=now["queueBytes"],
                         oldSent=prior["nonemptyBytes"],sent=now["nonemptyBytes"])
            if regular:
                if label=="unknown":
                    count["unknown"]+=1
                elif (label=="uniform") == (not c["keep"]):
                    count["exact"]+=1
                else:
                    count["wrong"]+=1
            else:
                count["guardFailures"]+=int(not kept or not old or label!="unknown")
        if regular:
            count[measure_study._matrix(c["keep"],kept)] += 1
            count["old_"+measure_study._matrix(c["keep"],old)] += 1
        count.update(selected=int(kept),oldSelected=int(old),lost=int(not kept and old and c["keep"]))
        return count
    return dict(scan=scan,**measure_study._summarize(rows,grade))


def observations(folder=ROOT):
    meta=read(folder/"checks.json")
    _check(register()==meta["registration"] and fixed.selector(tasks())==(folder/"calls.yml").read_bytes(),
           "changed problems or selectors")
    results=score(branch_probe.load(folder/"replies.json.gz",meta["raw"]))
    _check(atlas._hash(results)==meta["scores"],"different observations")
    return results


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture",type=Path)
    args=parser.parse_args()
    if args.capture:
        capture(args.capture)
    print(dict(observations(args.capture or ROOT)["total"]))
