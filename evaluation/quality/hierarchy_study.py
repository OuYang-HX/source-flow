"""Frozen finite alias lessons and a regression against the existing PointerBench cohort."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from . import (atlas, branch_probe, hierarchy_cases as cards, indexed_study as prior,
               local_identity as local, pointer_bench as pb)
from .replay import _check
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "hierarchy"
PRIOR = "d760a44f4301d0767ffcc391048839f0239c47b70d03098f80231d3df1c3a01c"
OPTIONS = dict(dispatch="allocated")


def register():
    paths = [Path(m.__file__) for m in (prior, cards, local, pb)]
    return dict(scripts={p.name: digest(p) for p in [Path(__file__), *paths]},
                cases=atlas._hash(cards.cases()), snapshot=pb.INPUT_HASH, inventory=pb.INVENTORY_HASH,
                earlier=PRIOR, contract=OPTIONS)


def earlier():
    packet = branch_probe.load(prior.ROOT / "replies.json.gz", PRIOR)
    _check(prior.score(packet)["public"] == dict(inputs=74, gained=5, lost=0, conflicts=0, wrong=0, unknown=22),
           "changed prior evidence")
    return packet


def score(packet):
    baseline = earlier()
    lessons = {c["id"]: c for c in cards.cases()}
    _check(len(lessons) == 24 and lessons.keys() == packet["lessons"].keys(), "lesson denominator")
    counts = {m: {} for m in ("default", "allocated")}
    for tag, c in lessons.items():
        answers = packet["lessons"][tag]
        _check(answers.keys() == counts.keys(), "missing variant")
        for mode, answer in answers.items():
            f = prior._fact(answer)
            label, masks = prior._teaching(c, f)
            if c["expected"] == "unknown":
                outcome = "guard" if not f["complete"] and label == "unknown" else "guardFailure"
            elif label == "unknown":
                outcome = "unknown"
            elif label != c["expected"] or masks != c["equalRows"]:
                outcome = "wrong"
            else:
                outcome = "exact"
            for key in ("total", c["split"], c["family"]):
                counts[mode].setdefault(key, Counter())[outcome] += 1
    _check(packet["public"].keys() == baseline["public"].keys(), "public denominator")
    public = Counter()
    matrices = {k: Counter() for k in ("previous", "allocated", "combined")}
    for r in baseline["prior"]["rows"]:
        i = str(r["case"])
        old, label = baseline["public"][i], r["expected"]
        def predict(answer):
            return local.prediction(prior._fact(answer), old["target"], old["peers"][str(r["pair"])])
        base = local.combine(r["reconciled"], predict(old["answer"]))
        new = predict(packet["public"][i])
        combined = local.combine(base, new)
        for m, value in zip(matrices, (base, new, combined), strict=True):
            matrices[m][f"{label}/{value}"] += 1
        public.update(inputs=1, gained=int(base == "unknown" and combined == label),
                      lost=int(base == label and combined != label), unknown=int(combined == "unknown"),
                      conflicts=int({base, new} == {"alias", "distinct"}),
                      wrong=int(combined != "unknown" and combined != label),
                      standaloneWrong=int(new != "unknown" and new != label))
    return dict(lessons=counts, public=public, matrices=matrices)


def capture(folder, directory):
    files, inv = pb.verified(directory)
    helpers = {k: files[k] for k in sorted(pb.HELPERS)}
    baseline = earlier()
    times = Counter()
    packet = dict(lessons={}, public={})

    def run(i, name, sources, path, span):
        answers = {}
        modes = [("default", None), ("allocated", OPTIONS)]
        for mode, option in (modes if i % 2 else reversed(modes)):
            start = perf_counter_ns()
            answers[mode] = prior.observe(sources, path, span, option)
            times[name + "-" + mode] += perf_counter_ns() - start
        return answers

    for i, c in enumerate(cards.cases()):
        packet["lessons"][c["id"]] = run(i, "lesson", c["files"], c["file"], (c["start"], c["end"]))
    for i, k in enumerate(sorted(baseline["public"], key=int)):
        c = inv["cases"][int(k)]
        path = c["file"]
        pair = run(i, "public", {path: files[path], **helpers}, path, c["span"])
        _check(prior._fact(pair["default"]) == baseline["prior"]["reports"][k], "default changed")
        packet["public"][k] = pair["allocated"]
    result = score(packet)
    folder.mkdir(parents=True, exist_ok=False)
    atlas._save(folder / "checks.json", dict(engine=engine_digest(), registration=register(), timesNs=dict(times),
                raw=branch_probe.save(folder / "replies.json.gz", packet), scores=atlas._hash(result)))
    print(result["public"], result["lessons"]["allocated"]["total"])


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
