"""Outcome-level observations on exactly the frozen public Java field exercise."""
import argparse
from collections import Counter
import json
from pathlib import Path
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from jstring import Inspector, Request
from . import atlas, branch_probe, if_presence as previous
from .replay import _check
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "if_outcomes"
PRIOR = HERE / "results" / "if_record_calls"
OPTIONS = dict(previous.OPTIONS, conditions="outcomes")


def registration():
    return dict(question=OPTIONS, script=digest(Path(__file__)), prior=digest(PRIOR/"checks.json"),
                source=previous.register())


def capture(directory, folder):
    frozen = previous.seed()
    cases, labels = previous.old.panel(directory)
    _check(labels == frozen["labels"], "changed teaching labels")
    data, times = {}, Counter()
    for key, (source, field, target) in cases.items():
        file = key + ".java"
        view = Inspector({file: source})
        points = previous.old.anchors(view, file, field, target)
        data[key] = []
        for point, old in zip(points, frozen["answers"][key]["points"], strict=True):
            entry = point.pop("entry")
            _check(point == old and ["calls-java", *point["span"]] in frozen["hits"][file], "changed public call")
            pair = {}
            for mode in previous.old.STORAGE:
                opts = dict(OPTIONS, storage=mode, inputMask=old["mask"], outputMask=1, entry=entry)
                request = Request(file, *old["span"], "argument_dependency", opts)
                start = perf_counter_ns()
                r = view.decide(request).to_dict()
                times[mode] += perf_counter_ns()-start
                _check(r["reason"] in ("solved", "unsupported", "exhausted"), "unexpected decision")
                pair[mode] = r["answer"]["facts"]["argument_dependency"]
            data[key].append(pair)
    scores = score(data)
    folder.mkdir(parents=True, exist_ok=False)
    atlas._save(folder/"checks.json", dict(engine=engine_digest(), registration=registration(), timesNs=times,
                raw=branch_probe.save(folder/"replies.json.gz", data), scores=scores))


def score(data):
    frozen = previous.seed()
    prior = previous.observations(PRIOR)["scores"]["observation"]
    old_data = branch_probe.load(PRIOR/"replies.json.gz", read(PRIOR/"checks.json")["raw"])
    _check(data.keys() == frozen["labels"].keys(), "missing field observations")
    counts, rows = Counter(), {}
    for k, pairs in data.items():
        values = []
        for pair, before, spot in zip(pairs, old_data[k], frozen["answers"][k]["points"], strict=True):
            counts["calls"] += 1
            _check(pair.keys() == set(previous.old.STORAGE), "missing evidence")
            available = set()
            for mode, f in pair.items():
                value = f["comparison"]
                _check(value in ("unknown","absent","present") and (value!="unknown")==f["complete"]
                       and f["complete"] == (f["status"]=="solved"), "inconsistent dependency answer")
                if value == "unknown":
                    counts["lost"] += int(before[mode]["complete"])
                    continue
                a, b = spot["span"]
                c, d = spot["declaration"]
                _check(f["site"]["byteOffset"] == dict(start=a, end=b)
                       and f["staticFields"][spot["field"]]["byteOffset"] == dict(start=c, end=d)
                       and all(f[t] == v for t,v in OPTIONS.items()) and f["storage"] == mode
                       and f["inputMask"] == spot["mask"] and f["outputMask"] == 1
                       and len(f["dependencies"]) == 1 and f["structuralDependencies"] == before[mode]["dependencies"]
                       and (value == "present") == bool(f["dependencies"][0] & spot["mask"])
                       and f["dependencies"][0] == f["valueDependencies"][0] | f["conditionDependencies"][0]
                       and not f["occurrenceDependencies"] & ~f["conditionDependencies"][0]
                       and not f["dependencies"][0] & ~f["structuralDependencies"][0]
                       and (spot["direct"] or f["observationGuards"]), "unverified observations")
                counts["pairs"] += int("pairedObservation" in f)
                counts["merged"] += len(f["equivalentValues"])
                available.add(value)
            counts["conflicts"] += int(len(available)>1)
            values.append(next(iter(available)) if len(available)==1 else "unknown")
        _check(values, "missing observation sites")
        result = "present" if "present" in values else "unknown" if "unknown" in values else "absent"
        rows[k] = dict(status="located", decisions={"outcomes": dict(comparison=result)})
    scores = previous.old.roster.score(frozen["labels"], rows, ("outcomes",))["outcomes"]
    return dict(counts=counts, prior=prior, outcomes=scores)


def observations(folder=ROOT):
    stamp = read(folder/"checks.json")
    _check(stamp["registration"] == registration(), "changed exercise")
    result = score(branch_probe.load(folder/"replies.json.gz", stamp["raw"]))
    _check(result == stamp["scores"], "changed scoring")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixtures", type=Path)
    parser.add_argument("--capture", type=Path)
    parser.add_argument("--verify", type=Path, default=ROOT)
    args = parser.parse_args()
    if args.capture:
        _check(args.fixtures, "missing teaching sources")
        capture(args.fixtures, args.capture)
    print(json.dumps(observations(args.capture or args.verify), sort_keys=True))
