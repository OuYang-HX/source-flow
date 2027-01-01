"""One Java heap per query. Compare with each narrow contract and archived observations."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from . import (atlas, branch_probe, hierarchy_cases, hierarchy_study as hierarchy, indexed_cases,
               indexed_study as prior, local_identity as local, mixed_heap_cases as cards, pointer_bench as pb)
from .replay import _check
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "mixed_heap"
HIERARCHY = "9f9da1f6fa8150872f8cf59e148eb6000b3d0bb0271cb3c6ed70fc9616fff0a5"
MODES = dict(indexed=prior.OPTIONS, allocated=hierarchy.OPTIONS, mixed=dict(prior.OPTIONS, **hierarchy.OPTIONS))


def tasks():
    groups = dict(indexed=indexed_cases.cases(), allocated=hierarchy_cases.cases(), mixed=cards.cases())
    _check({k: len(v) for k, v in groups.items()} == dict(indexed=64, allocated=24, mixed=24), "changed lessons")
    return {c["id"]: (source, c) for source, cases in groups.items() for c in cases}


def register():
    paths = [Path(m.__file__) for m in (cards, indexed_cases, hierarchy_cases, hierarchy, prior, local, pb)]
    return dict(scripts={p.name: digest(p) for p in [Path(__file__), *paths]}, cases=atlas._hash(tasks()),
                contracts=MODES, sources=pb.INPUT_HASH, inventory=pb.INVENTORY_HASH,
                previous=[hierarchy.PRIOR, HIERARCHY])


def baseline():
    a = hierarchy.earlier()
    b = branch_probe.load(hierarchy.ROOT / "replies.json.gz", HIERARCHY)
    _check(hierarchy.score(b)["public"]["unknown"] == 16, "changed hierarchy baseline")
    return a, b


def _rates(row, c, source, mode):
    f = prior._fact(row)
    if not f["complete"]:
        return "guard" if c["expected"] == "unknown" else "unknown"
    if c["expected"] == "unknown":
        return "guardFailure"
    if source == "mixed" and mode == "mixed":
        _check(f.get("dispatch") == "allocated" and f.get("storage") == "indexed"
               and f["accesses"] and f["calls"], "expected container and dispatch evidence")
    # Pure hierarchy exercises have no indexed operation. Compare the same
    # variables and per-mask identities without demanding container evidence.
    view = dict(f, storage=None) if source == "allocated" else f
    label, masks = prior._teaching(c, view)
    if label == "unknown":
        return "unknown"
    return "exact" if (label, masks) == (c["expected"], c["equalRows"]) else "wrong"


def score(packet):
    a, b = baseline()
    rows = tasks()
    _check(len(rows) == 112 and rows.keys() == packet["lessons"].keys(), "changed cohort")
    groups = {}
    for k, (source, c) in rows.items():
        answers = packet["lessons"][k]
        _check(set(answers) == (set(MODES) if source == "mixed" else {"mixed"}), "unpaired observations")
        for mode, row in answers.items():
            label = _rates(row, c, source, mode)
            for group in ("total", c["split"]):
                groups.setdefault(source, {}).setdefault(mode, {}).setdefault(group, Counter())[label] += 1
    public = Counter()
    matrices = {k: Counter() for k in ("previous", "mixed", "combined")}
    _check(packet["public"].keys() == a["public"].keys(), "different selection")
    for r in a["prior"]["rows"]:
        k, label = str(r["case"]), r["expected"]
        meta = a["public"][k]
        def predict(answer):
            return local.prediction(prior._fact(answer), meta["target"], meta["peers"][str(r["pair"])])
        old = local.combine(local.combine(r["reconciled"], predict(meta["answer"])), predict(b["public"][k]))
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

    def run(group, mode, sources, path, span):
        start = perf_counter_ns()
        result = prior.observe(sources, path, span, MODES[mode])
        times[group + "-" + mode] += perf_counter_ns() - start
        return result

    for i, (key, (source, c)) in enumerate(tasks().items()):
        modes = list(MODES) if source == "mixed" else ["mixed"]
        n = i % len(modes)
        packet["lessons"][key] = {m: run(source, m, c["files"], c["file"], (c["start"], c["end"]))
                                  for m in modes[n:] + modes[:n]}
    a, _ = baseline()
    for k in sorted(a["public"], key=int):
        c = inv["cases"][int(k)]
        path = c["file"]
        packet["public"][k] = run("public", "mixed", {path: files[path], **helpers}, path, c["span"])
    result = score(packet)
    folder.mkdir(parents=True, exist_ok=False)
    atlas._save(folder / "checks.json", dict(engine=engine_digest(), registration=register(), timesNs=dict(times),
                raw=branch_probe.save(folder / "replies.json.gz", packet), scores=atlas._hash(result)))
    print(result["public"], result["lessons"]["mixed"]["mixed"]["total"])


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
