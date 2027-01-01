"""Compare value paths, conservative retention, and observation controls on identical field anchors."""
import argparse
from collections import Counter
import json
from pathlib import Path
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from jstring import Inspector, Request
from . import atlas, branch_probe, if_field_inputs as old
from .replay import _check
from .scaling import HERE, read, digest

ROOT = HERE / "results" / "if_presence"
OPTIONS = dict(old.OPTIONS, conditions="observation")


def register():
    return dict(script=digest(Path(__file__)), source=digest(old.ROOT/"checks.json"),
                baseline=old.registration(), contract=OPTIONS)


def seed():
    old.observations()
    return branch_probe.load(old.ROOT/"replies.json.gz", read(old.ROOT/"checks.json")["raw"])


def observe(directory, saved):
    cases, labels = old.panel(directory)
    _check(labels == saved["labels"], "different teaching roster")
    data, times = {}, Counter()
    for k, (src, source, name) in cases.items():
        file = k + ".java"
        view = Inspector({file:src})
        spans = old.anchors(view, file, source, name)
        reference = saved["answers"][k]["points"]
        data[k] = []
        for spot, match in zip(spans, reference, strict=True):
            entry = spot.pop("entry")
            _check(spot == match and ["calls-java", *spot["span"]] in saved["hits"][file], "different call")
            pair = {}
            for storage in old.STORAGE:
                config = dict(OPTIONS, entry=entry, inputMask=spot["mask"], outputMask=1, storage=storage)
                req = Request(file, *spot["span"], "argument_dependency", config)
                start = perf_counter_ns()
                ans = view.decide(req).to_dict()
                times[storage] += perf_counter_ns()-start
                _check(ans["reason"] in ("solved", "unsupported", "exhausted"), "unexpected response")
                pair[storage] = ans["answer"]["facts"]["argument_dependency"]
            data[k].append(pair)
    return data, times


def score(data, saved):
    _check(data.keys() == saved["labels"].keys(), "changed set of decisions")
    counts, rows = Counter(), {}
    for k, pairs in data.items():
        values = []
        for pair, spot in zip(pairs, saved["answers"][k]["points"], strict=True):
            counts["calls"] += 1
            _check(pair.keys() == set(old.STORAGE), "missing evidence")
            available = set()
            for mode, f in pair.items():
                result = f["comparison"]
                _check(result in ("unknown","absent","present") and (result!="unknown")==f["complete"]
                       and f["complete"] == (f["status"]=="solved"), "inconsistent dependency answer")
                if result == "unknown":
                    continue
                a,b = spot["span"]
                c,d = spot["declaration"]
                _check(f["site"]["byteOffset"] == dict(start=a,end=b)
                       and f["staticFields"][spot["field"]]["byteOffset"] == dict(start=c,end=d)
                       and all(f[t] == v for t,v in OPTIONS.items()) and f["storage"] == mode
                       and f["inputMask"] == spot["mask"] and f["outputMask"] == 1
                       and len(f["dependencies"]) == 1
                       and (result == "present") == bool(f["dependencies"][0] & spot["mask"])
                       and f["dependencies"][0] == f["valueDependencies"][0] | f["conditionDependencies"][0]
                       and not f["occurrenceDependencies"] & ~f["conditionDependencies"][0]
                       and (spot["direct"] or f["observationGuards"]), "unverified observation controls")
                available.add(result)
            counts["conflicts"] += int(len(available)>1)
            value = next(iter(available)) if len(available)==1 else "unknown"
            values.append(value)
            counts["guarded" if not spot["direct"] else "ordinary"] += 1
            if not spot["direct"]:
                counts["guarded_"+value] += 1
        _check(values, "missing control observations")
        combined = "present" if "present" in values else "unknown" if "unknown" in values else "absent"
        rows[k] = dict(status="located",decisions=dict(observation=dict(comparison=combined)))
    return dict(counts=counts, scores=dict(old.score(saved)["scores"],
                **old.roster.score(saved["labels"], rows, ("observation",))))


def capture(directory, folder):
    frozen = seed()
    data, times = observe(directory, frozen)
    result = score(data, frozen)
    folder.mkdir(exist_ok=False, parents=True)
    atlas._save(folder/"checks.json", dict(engine=engine_digest(), registration=register(), timesNs=times,
                raw=branch_probe.save(folder/"replies.json.gz",data), result=result))
    print(result["counts"],result["scores"]["observation"]["total"])


def observations(folder=ROOT):
    stamp = read(folder/"checks.json")
    _check(stamp["registration"] == register(), "changed observer")
    result = score(branch_probe.load(folder/"replies.json.gz", stamp["raw"]), seed())
    _check(result == stamp["result"], "different scoring")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--java-source",type=Path)
    parser.add_argument("--capture",type=Path)
    parser.add_argument("--verify",type=Path,default=ROOT)
    args = parser.parse_args()
    if args.capture:
        if not args.java_source:
            parser.error("--capture requires --java-source")
        capture(args.java_source,args.capture)
    else:
        print(json.dumps(observations(args.verify),sort_keys=True))
