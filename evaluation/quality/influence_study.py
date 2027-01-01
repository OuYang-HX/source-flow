"""Grouped influence with hand-labelled truth tables and previously located drawing inputs."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from jstring.review import review
from jstring.review_context import context_json
from . import (atlas, boolean_locator, branch_probe, influence_cases, measure_study,
               question_panel as panel, sigil_study)
from .replay import _check
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "influence"
PRIOR = "a8602961100937a103b27271f23c4b2c1076be7f22c5f5dab6c78936511e48ab"
QUEUE = "input-influence"
FACT = "input_influence"


def tasks():
    rows = {}
    for c in influence_cases.cases():
        args = dict(model="boolean", mask=c["mask"])
        if c["language"] == "sql":
            args.update(model="sql-boolean", nulls="possible")
        rows[c["id"]] = dict(c, options=args, fact=FACT, group="truth",
                             argStart=c["start"], argEnd=c["end"])
    for name, c in sigil_study.tasks().items():
        active = c["matching"]
        table = None if active is None else [i in active for i in range(2)]
        label = "unknown" if table is None else "stable" if table[0] == table[1] else "changes"
        rows[name] = dict(c, options=dict(c["options"], model="symbol", mask=1),
                          expected=label, mask=1, outcomes=table, fact=FACT, group="symbol")
    _check(len(rows) == 658, "changed population")
    return rows


def register():
    modules = (boolean_locator, panel, influence_cases, sigil_study, measure_study)
    rules = sorted(boolean_locator.RULES.glob("*.yml"))
    return dict(prior=PRIOR, cases=atlas._hash(tasks()),
                files={p.name: digest(p) for p in [Path(__file__), *[Path(m.__file__) for m in modules], *rules]})


def _reached(rows, hits):
    previous = branch_probe.load(sigil_study.ROOT / "replies.json.gz", PRIOR)
    _, arguments = panel.account(sigil_study.tasks(), previous["hits"])
    _check(hits.keys() == {c["file"] for c in rows.values() if c["group"] == "truth"}, "different files")
    return arguments | {k for k, c in rows.items() if c["group"] == "truth" and any(
        p["start"] == c["start"] and p["end"] == c["end"] for p in hits[c["file"]])}


def _measure(c, times):
    source = c["source"].encode()
    a, b = c["argStart"], c["argEnd"]
    hit = dict(file=c["file"], ruleId="selected" + c["group"], text=source[a:b].decode(),
               range=dict(byteOffset=dict(start=a, end=b)))
    start = perf_counter_ns()
    report = review(None, {c["file"]: source}, [hit], facts=FACT, contract=c["options"],
                    whole_match=True, include_values=True)
    first = perf_counter_ns()
    plain = context_json(report)
    second = perf_counter_ns()
    filtered = context_json(report, queue=QUEUE)
    last = perf_counter_ns()
    times.update(review=first-start, plain=second-first, queue=last-second)
    return dict(report=report, plain=len(plain), size=len(filtered), queue=json.loads(filtered)["queue"])


def _witness(c, f):
    radix = 3 if c["language"] == "sql" else 2
    size = 2 if c["group"] == "truth" else 1
    table = c["outcomes"]
    selected = [i for i in range(size) if c["mask"] & (1 << i)]
    if (f["radices"] != [radix] * size or f["rows"] != f["reached"] or f["rows"] != len(table)
            or f["selected"] != selected or f["changesReach"] or f["reachWitness"] is not None):
        return False
    if c["expected"] == "stable":
        return f["changeWitness"] is None and not f["changesValue"]
    a, b = f["changeWitness"]
    return (f["changesValue"] and 0 <= a < len(table) and 0 <= b < len(table) and table[a] != table[b]
            and all(a // radix**(size-i-1) % radix == b // radix**(size-i-1) % radix
                    for i in range(size) if i not in selected))


def score(packet):
    rows = tasks()
    reached = _reached(rows, packet["hits"])
    _check(reached == packet["answers"].keys(), "missing answers")

    def rate(k, c):
        actual, exact, sent = None, False, False
        counts = Counter(inputs=1, missing=int(k not in reached))
        if k in reached:
            f, sent, size = panel.check_page(packet["answers"][k], c, QUEUE)
            counts.update(size)
            actual = f.get("comparison", "unknown")
            if f["complete"]:
                _check(f["status"] == "solved" and f["assumptions"] and not f["reasons"], "bad fact")
                exact = actual == c["expected"] and _witness(c, f)
            else:
                _check(actual == "unknown" and f["reasons"], "partial influence")
        counts["selected"] += int(sent)
        if c["expected"] == "unknown":
            counts.update(guards=1, guardFailures=int(actual != "unknown" or not sent))
        else:
            counts[measure_study._matrix(c["expected"] == "changes", sent)] += 1
            counts["unknown" if actual in (None, "unknown") else "exact" if exact else "wrong"] += 1
        return counts
    return {group: measure_study._summarize({k: c for k, c in rows.items() if c["group"] == group}, rate)
            for group in ("truth", "symbol")}


def capture(folder):
    rows = tasks()
    start = perf_counter_ns()
    hits = boolean_locator.scan({c["file"]: c["source"] for c in rows.values() if c["group"] == "truth"},
                                os.environ.get("AST_GREP", "ast-grep"))
    times = Counter(locate=perf_counter_ns()-start)
    reached = _reached(rows, hits)
    packet = dict(hits=hits, answers={k: _measure(c, times) for k, c in rows.items() if k in reached})
    result = score(packet)
    folder.mkdir(parents=True, exist_ok=False)
    atlas._save(folder / "checks.json", dict(engine=engine_digest(), registration=register(), timesNs=times,
                raw=branch_probe.save(folder / "replies.json.gz", packet), scores=atlas._hash(result)))
    print({k: dict(v["total"]) for k, v in result.items()})


def observations(folder=ROOT):
    checks = read(folder / "checks.json")
    _check(checks["registration"] == register(), "changed inputs")
    panel_data = branch_probe.load(folder / "replies.json.gz", checks["raw"])
    result = score(panel_data)
    _check(atlas._hash(result) == checks["scores"], "changed grading")
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--capture", type=Path)
    cli.add_argument("--verify", type=Path, default=ROOT)
    args = cli.parse_args()
    if args.capture:
        capture(args.capture)
    else:
        print(json.dumps(observations(args.verify), sort_keys=True))
