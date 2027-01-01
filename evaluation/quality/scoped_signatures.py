"""Replay declarations unchanged and measure repeated head syntax with complete report comparison."""
import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from jstring.review import PreparedBase, review
from jstring.review_queue import select
from . import atlas, branch_probe, signatures_study as prior
from .replay import _check, _json
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "scoped_signatures"
REFERENCE = "1416c9a133f6d0b816d081f5e2c7fd6ff75a3de1e2982379c5a138a4623a4ec6"


def changes(folder):
    packet = branch_probe.load(folder/"replies.json.gz", read(folder/"checks.json")["raw"])
    previous = branch_probe.load(prior.ROOT/"replies.json.gz", REFERENCE)
    result = {}
    for panel in ("alone", "withSupport", "exercise"):
        current, old = packet[panel], previous[panel]
        _check(current.keys()==old.keys(), "changed return panel")
        counts = Counter()
        for k, group in current.items():
            data = [(old[k],group)] if panel=="exercise" else zip(old[k],group,strict=True)
            for a,b in data:
                if a["kept"] != b["kept"]:
                    counts["newlyRetained" if b["kept"] else "newlyDeferred"] += 1
                for x,y in zip(a["events"],b["events"],strict=True):
                    _check(x["span"] == y["span"], "different selected call")
                    counts[x["kind"]+"-"+y["kind"]] += 1
        result[panel] = dict(counts)
    return result


def pair(files, records, seed):
    start = perf_counter_ns()
    report = review(None, files, records, facts=prior.OLD.FACT, contract=prior.OPTIONS, whole_match=True,
                    prepared_head=seed)
    retained, summary = select(report, prior.QUEUE)
    elapsed = perf_counter_ns()-start
    return elapsed, _json([report, retained, summary])


def timing(archive):
    data = prior.OLD.prior.syntax._inputs(archive)
    support = prior._support(archive)
    start = perf_counter_ns()
    seed = PreparedBase(support,records_only=True)
    durations = Counter(prepare=perf_counter_ns()-start)
    trace = sha256()
    for index, c in enumerate(prior.OLD.prior.packets()[0]["cases"]):
        source = data.pop(prior.OLD.prior.runtime._name(c["number"]))[-1]
        files = {prior.MAIN:source,**support}
        records = [dict(file=prior.MAIN,ruleId="method",text=source[a:b].decode(),
                        range=dict(byteOffset=dict(start=a,end=b))) for a,b in c["declarations"]]
        outputs = []
        for label in (("cold","reuse") if index % 2 == 0 else ("reuse","cold")):
            ns,raw = pair(files, records, seed if label=="reuse" else None)
            durations[label] += ns
            outputs.append(raw)
        _check(outputs[0]==outputs[1], "head reuse changed report or selection")
        trace.update(sha256(outputs[0]).digest())
    _check(not data and index==394, "missing head snapshots")
    return dict(reports=index+1, sha256=trace.hexdigest(), timesNs=durations)


def observations(folder=ROOT):
    result = prior.observations(folder)
    stamp = read(folder/"reuse.json")
    _check(stamp["adapter"]==digest(Path(__file__)) and stamp["changes"]==changes(folder)
           and stamp["engine"]==read(folder/"checks.json")["engine"], "changed declaration comparison")
    return dict(result,changes=stamp["changes"],timing=stamp["timing"])


def capture(archive,folder):
    prior.capture(archive,folder)
    atlas._save(folder/"reuse.json", dict(adapter=digest(Path(__file__)),engine=engine_digest(),
                changes=changes(folder),timing=timing(archive)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path)
    parser.add_argument("--archive", type=Path)
    args = parser.parse_args()
    if args.capture:
        _check(args.archive, "missing original archive")
        capture(args.archive,args.capture)
    result = observations(args.capture or ROOT)
    print(result["changes"],result["timing"])
