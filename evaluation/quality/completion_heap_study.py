"""Compare Java reference identities after explicit control and abrupt transfers."""
import argparse
from collections import Counter
import json
from pathlib import Path
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from . import (atlas, branch_probe, completion_heap_cases as cards, member_heap_study as base, mixed_heap_study as previous,
               indexed_study as prior, local_identity as local, pointer_bench as pb)
from .replay import _check
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "completion_heap"
PRIOR = "cf73951d1e87f0cc0a64a1fbba3b2a228381517a85689fdf9e0ee1ca9edb491c"
MEMBERS = "e018ddadc773f75c00bfec09890a8f8d5ce614fd476c34195667702f00a48de9"
OPTIONS = {"scope": "completion"}


def tasks():
    result = {}
    mark = b"boolean mark = flag;"
    for c in cards.cases():
        source = c["source"].encode()
        _check(source.count(mark)==1, "expected one observation")
        x = source.index(mark)
        result[c["id"]] = dict(c, files={"Palette.java":c["source"]},file="Palette.java",start=x,end=x+len(mark))
    _check(len(result)==28, "different drawing set")
    return result


def register():
    paths = [Path(m.__file__) for m in (cards, base, previous, prior, local, pb)]
    return dict(scripts={p.name:digest(p) for p in [Path(__file__), *paths]}, cases=atlas._hash(tasks()),
                contract=OPTIONS, sources=pb.INPUT_HASH, inventory=pb.INVENTORY_HASH, previous=MEMBERS)


def _lesson(c, fact):
    if c["group"]=="guard":
        return "guardFailures" if fact["complete"] else "protected"
    if not fact["complete"]:
        return "unknown"
    names = [v["name"] for v in fact["variables"]]
    if any(names.count(v)!=1 for v in ("left","right")):
        return "wrong"
    a,b = names.index("left"),names.index("right")
    rows = fact["paths"]
    if any(r["objects"][i] is None for r in rows for i in (a,b)):
        return "unknown"
    reached = [p["mask"] for p in rows]
    equal = [p["mask"] for p in rows if p["objects"][a]==p["objects"][b]]
    ids = {fact["variables"][i]["id"] for i in (a,b)}
    relation = [p["relation"] for p in fact["pairs"] if {p["left"],p["right"]}==ids]
    expected = "distinct" if not c["equal"] else "must" if c["equal"]==c["reached"] else "may"
    ok = (reached == c["reached"] and equal == c["equal"] and relation == [expected]
          and [r["mask"] for r in fact["outcomes"] if r["outcome"]=="reached"]==reached
          and fact["scope"]=="completion" and fact["assumptions"])
    return "exact" if ok else "wrong"


def score(packet):
    a,b = previous.baseline()
    cached = branch_probe.load(previous.ROOT / "replies.json.gz", PRIOR)
    members = branch_probe.load(base.ROOT / "replies.json.gz", MEMBERS)
    _check(base.score(members)["public"]["unknown"]==13, "different baseline")
    rows = tasks()
    _check(rows.keys()==packet["lessons"].keys(), "different exercises")
    groups = {}
    for k,c in rows.items():
        label = _lesson(c,prior._fact(packet["lessons"][k]))
        for group in ("total",c["split"]):
            groups.setdefault(group,Counter())[label] += 1
    public = Counter()
    matrices = {k: Counter() for k in ("previous", "completion", "combined")}
    _check(packet["public"].keys() == a["public"].keys(), "different selection")
    for r in a["prior"]["rows"]:
        k, label = str(r["case"]), r["expected"]
        meta = a["public"][k]
        def predict(answer):
            return local.prediction(prior._fact(answer), meta["target"], meta["peers"][str(r["pair"])])
        old = local.combine(local.combine(r["reconciled"], predict(meta["answer"])), predict(b["public"][k]))
        old = local.combine(old, predict(cached["public"][k]))
        old = local.combine(old, predict(members["public"][k]))
        new = predict(packet["public"][k])
        f = prior._fact(packet["public"][k])
        if not f["complete"]:
            public["unreached" if f.get("controlComplete") else f["status"]] += 1
        combined = local.combine(old, new)
        for m, value in zip(matrices, (old, new, combined), strict=True):
            matrices[m][f"{label}/{value}"] += 1
        public.update(inputs=1, gained=int(old == "unknown" and combined == label),
                      lost=int(old == label and combined != label), unknown=int(combined == "unknown"),
                      conflicts=int({old, new} == {"alias", "distinct"}),
                      wrong=int(combined != "unknown" and combined != label),
                      standaloneWrong=int(new != "unknown" and new != label))
    return dict(lessons=groups, public=public, matrices=matrices)


def capture(folder, directory):
    files, inv = pb.verified(directory)
    helpers = {k: files[k] for k in sorted(pb.HELPERS)}
    times = Counter()
    packet = dict(lessons={}, public={})

    def run(group, sources, path, span):
        start = perf_counter_ns()
        result = prior.observe(sources, path, span, OPTIONS)
        times[group] += perf_counter_ns() - start
        return result

    for key, c in tasks().items():
        packet["lessons"][key] = run("lessons", c["files"], c["file"], (c["start"], c["end"]))
    a, _ = previous.baseline()
    for k in sorted(a["public"], key=int):
        c = inv["cases"][int(k)]
        path = c["file"]
        packet["public"][k] = run("public", {path: files[path], **helpers}, path, c["span"])
    result = score(packet)
    folder.mkdir(parents=True, exist_ok=False)
    atlas._save(folder / "checks.json", dict(engine=engine_digest(), registration=register(), timesNs=dict(times),
                raw=branch_probe.save(folder / "replies.json.gz", packet), scores=atlas._hash(result)))
    print(result["public"], result["lessons"]["total"])


def observations(folder=ROOT):
    checks = read(folder / "checks.json")
    _check(checks["registration"] == register(), "different sources or grading")
    result = score(branch_probe.load(folder / "replies.json.gz", checks["raw"]))
    _check(atlas._hash(result) == checks["scores"], "changed replay")
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--capture", type=Path)
    cli.add_argument("--pointer", type=Path)
    cli.add_argument("--verify", type=Path, default=ROOT)
    args = cli.parse_args()
    if args.capture:
        if not args.pointer:
            cli.error("expected --pointer for capture")
        capture(args.capture, args.pointer)
    else:
        print(json.dumps(observations(args.verify), sort_keys=True))
