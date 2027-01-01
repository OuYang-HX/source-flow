"""Probe Java member classes and definitely assigned shared slots on registered alias observations."""
import argparse
from collections import Counter
import json
from pathlib import Path
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from . import (atlas, branch_probe, member_heap_cases as cards, mixed_heap_study as previous,
               indexed_study as prior, local_identity as local, pointer_bench as pb)
from .replay import _check
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "member_heap"
PRIOR = "cf73951d1e87f0cc0a64a1fbba3b2a228381517a85689fdf9e0ee1ca9edb491c"
OPTIONS = {"scope": "members"}


def tasks():
    rows = {c["id"]: c for c in cards.cases()}
    _check(len(rows) == 30, "different member exercises")
    return rows


def register():
    paths = [Path(m.__file__) for m in (cards, previous, prior, local, pb)]
    return dict(scripts={p.name: digest(p) for p in [Path(__file__), *paths]}, cases=atlas._hash(tasks()),
                contract=OPTIONS, sources=pb.INPUT_HASH, inventory=pb.INVENTORY_HASH, previous=PRIOR)


def score(packet):
    a, b = previous.baseline()
    cached = branch_probe.load(previous.ROOT / "replies.json.gz", PRIOR)
    prior_scores = previous.score(cached)
    _check(prior_scores["public"]["unknown"] == 16, "changed public baseline")
    rows = tasks()
    _check(rows.keys() == packet["lessons"].keys(), "changed cohort")
    groups = {}
    for k, c in rows.items():
        fact = prior._fact(packet["lessons"][k])
        actual, equal = prior._teaching(c, fact)
        if c["expected"] == "unknown":
            label = "protected" if not fact["complete"] else "guardFailures"
        elif not fact["complete"] or actual == "unknown":
            label = "unknown"
        else:
            _check(fact.get("scope") == "members" and fact["assumptions"], "missing member context")
            label = "exact" if (actual, equal) == (c["expected"], c["equalRows"]) else "wrong"
        for group in ("total", c["split"], c["family"]):
            groups.setdefault(group, Counter())[label] += 1
    public = Counter()
    matrices = {k: Counter() for k in ("previous", "members", "combined")}
    _check(packet["public"].keys() == a["public"].keys(), "different selection")
    for r in a["prior"]["rows"]:
        k, label = str(r["case"]), r["expected"]
        meta = a["public"][k]
        def predict(answer):
            return local.prediction(prior._fact(answer), meta["target"], meta["peers"][str(r["pair"])])
        old = local.combine(local.combine(r["reconciled"], predict(meta["answer"])), predict(b["public"][k]))
        old = local.combine(old, predict(cached["public"][k]))
        new = predict(packet["public"][k])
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
