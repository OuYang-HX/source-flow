"""Route all historical drawing calls by declared role without changing the label set."""
import argparse
from collections import Counter
import json
from pathlib import Path
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from jstring.review import review
from jstring.review_context import context_json
from . import atlas, branch_probe, split_handles_study, typestate_study
from .replay import _check
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "marker_roles"
STUDIES = {"linear":typestate_study, "conditional":split_handles_study}
OLD = "handle-state"
NEW = "handle-observations"


def inputs():
    for label, study in STUDIES.items():
        raw = read(study.ROOT/"checks.json")
        _check(raw["registration"] == study.register(), "different frozen questions")
        rows = study.tasks()
        packet = branch_probe.load(study.ROOT/"replies.json.gz", raw["raw"])
        for name, (key, src, _) in study.calls.population(rows).items():
            c = rows[key]
            data = src.encode()
            marks = [dict(file=c["file"], ruleId=rule, text=data[a:b].decode(),
                          range=dict(byteOffset=dict(start=a, end=b)))
                     for rule, a, b in packet["hits"][name]]
            yield label, key, c, data, marks, packet["answers"][key]["report"]["items"][0]["after"]


def register():
    return dict(script=digest(Path(__file__)), sources={
        label:digest(study.ROOT/"checks.json") for label,study in STUDIES.items()})


def _run(c, data, marks, queue, times):
    options = dict(c["options"])
    if queue == NEW:
        options.update(classify="markers")
    start = perf_counter_ns()
    report = review(None, {c["file"]:data}, marks, facts=c["fact"], contract=options, whole_match=True)
    mid = perf_counter_ns()
    page = context_json(report, queue=queue)
    times[queue+"Page"] += perf_counter_ns()-mid
    times[queue] += mid-start
    return dict(report=report, size=len(page), queue=json.loads(page)["queue"])


def _span(obj):
    pos = obj["byteOffset"]
    return pos["start"], pos["end"]


def _wire(saved, mode, marks):
    page = context_json(saved["report"], queue=mode)
    items = json.loads(page)
    q = items["queue"]
    _check(not items["omitted"] and saved["size"] == len(page) and q == saved["queue"]
           and len(marks)==q["pending"] and len(items["items"])==q["selected"], "different queue")
    after = {_span(item["after"]):item["after"] for item in saved["report"]["items"]}
    _check(len(marks) == len(after) and {_span(m["range"]) for m in marks} == after.keys(), "changed candidates")
    return after, {_span(item["after"]) for item in items["items"]}


def score(packets):
    counts = {k:Counter() for k in STUDIES}
    seen = set()
    for label, key, c, data, marks, original in inputs():
        name = label + "/" + key
        seen.add(name)
        group = counts[label]
        old, new = packets[name][OLD], packets[name][NEW]
        before, first = _wire(old, OLD, marks)
        after, last = _wire(new, NEW, marks)
        target = (c["start"], c["end"])
        _check(before[target] == after[target] == original, "different original selected result")
        _check((target in first) == (target in last) == (c["expected"] != "absent"),
               "labelled queue regression")
        support = 0
        group.update(pages=1, total=len(marks), old=len(first), selected=len(last),
                     oldBytes=old["size"], newBytes=new["size"],
                     oldSent=old["size"] if first else 0, newSent=new["size"] if last else 0)
        for site in after:
            if site == target:
                group["label_" + c["expected"]] += 1
                continue
            fact = after[site]["facts"][c["fact"]]
            if fact.get("comparison") == "support":
                proof = fact["marker"]
                role = proof["role"]
                expected = (sorted(c["options"]["transitions"])[proof["operation"]]
                            if role=="transition" else c["options"][role])
                a,b = site
                d,e = _span(proof["declaration"])
                _check(role in ("acquire","otherAcquire","release","transition")
                       and site in first and site not in last and _span(proof["call"]) == site
                       and data[a:b].split(b"(",1)[0] == expected.encode() and
                       expected.encode()+b"(" in data[d:e] and 0 <= d < e <= len(data),
                       "incorrect role or selection")
                support += 1
                group["support_"+role] += 1
            else:
                group["other"] += 1
                _check((site in first)==(site in last), "different unclassified routing")
        _check(new["queue"]["supporting"] == support == len(first)-len(last), "missing role detail")
    _check(seen==packets.keys() and counts["linear"]["total"]==3090
           and counts["conditional"]["total"]==2100, "changed denominators")
    return counts


def capture(folder):
    packets, times = {}, Counter()
    for i,(label, key, c, data, marks, _) in enumerate(inputs()):
        order = (OLD, NEW) if i%2 else (NEW, OLD)
        packets[label+"/"+key] = {q:_run(c, data, marks, q, times) for q in order}
    counts = score(packets)
    folder.mkdir(parents=True, exist_ok=False)
    raw = branch_probe.save(folder/"replies.json.gz", packets)
    atlas._save(folder/"checks.json", dict(engine=engine_digest(), registration=register(),
                                           raw=raw, counts=counts, timesNs=times))


def observations(folder=ROOT):
    x = read(folder/"checks.json")
    _check(register()==x["registration"], "different measurement code or inputs")
    result = score(branch_probe.load(folder/"replies.json.gz", x["raw"]))
    _check(x["counts"]==result, "different counts")
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--capture", type=Path)
    args = p.parse_args()
    if args.capture:
        capture(args.capture)
    print(observations(args.capture or ROOT))
