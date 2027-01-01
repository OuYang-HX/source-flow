"""Re-evaluate the fixed public endpoints, reusing the original ast-grep ranges."""
import argparse
import json
from collections import Counter
from pathlib import Path
from time import perf_counter_ns

from . import public_lineage as base
from .replay import _check, _json
from .scaling import HERE, digest, read


ROOT = HERE / "results" / "lineage_delta"


def seed():
    base.observations()
    return read(base.ROOT / "observations.json")


def registration():
    return dict(adapter=digest(Path(__file__)), upstream=base.registration(),
                baseline=digest(base.ROOT / "observations.json"))


def compare(packet, answers):
    merged = dict(packet, answers=answers)
    before, after = base.score(packet), base.score(merged)
    changes = {k: Counter() for k in after["groups"]}
    for key, prev in packet["answers"].items():
        row, now = packet["roster"][key], answers[key]

        def label(a):
            if a["status"] != "solved":
                return "unknown"
            return "exact" if set(a["actual"]) == set(row["expected"]) else "wrong"

        kind = label(prev) + "-" + label(now)
        for tier in ("total", row["split"]):
            changes[tier][kind] += 1
    return dict(before=before["groups"], after=after["groups"], transitions=changes)


def capture(folder, destination):
    packet = seed()
    rows, population = base.roster(folder)
    _check(rows == packet["roster"], "changed public roster")
    answers = {}
    start = perf_counter_ns()
    for name, (key, source, _) in population.items():
        loc = base._pick(packet["hits"][name])
        if not loc:
            answers[key] = dict(status="unlocated", actual=[])
            continue
        data = source.encode()
        reply = base.Inspector({name: data}).decide(base.Request(name, *loc, base.FACT)).to_dict()
        status = reply["reason"]
        _check(status in base._DECISIONS, "unexpected lineage decision")
        fact = reply["answer"]["facts"][base.FACT] if status == "solved" else None
        answers[key] = dict(status=status, actual=base.endpoints(data, fact) if fact else [])
    elapsed = perf_counter_ns() - start
    checks = dict(engine=base.engine_digest(), registration=registration(), receipt=base._hash(answers),
                  scores=compare(packet, answers), timesNs=dict(evaluate=elapsed))
    destination.mkdir(parents=True, exist_ok=False)
    (destination / "answers.json").write_bytes(_json(answers))
    (destination / "checks.json").write_bytes(_json(checks))


def observations(folder=ROOT):
    checks, answers = read(folder / "checks.json"), read(folder / "answers.json")
    _check(checks["registration"] == registration() and checks["receipt"] == base._hash(answers),
           "changed lineage delta")
    result = compare(seed(), answers)
    _check(result == checks["scores"], "changed transition counts")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixtures", type=Path)
    parser.add_argument("--capture", type=Path)
    parser.add_argument("--verify", type=Path, default=ROOT)
    args = parser.parse_args()
    if args.capture:
        if not args.fixtures:
            parser.error("--capture requires --fixtures")
        capture(args.fixtures, args.capture)
    else:
        print(json.dumps(observations(args.verify), sort_keys=True))
