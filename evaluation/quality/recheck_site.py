"""Re-run registered site trials, reusing the checked locator positions only."""
from importlib import import_module
import json
from time import perf_counter_ns
from types import SimpleNamespace

from evaluation.cwe.replay import engine_digest
from . import atlas, branch_probe, record_panel, site_panel, site_trial
from .replay import _check
from .scaling import read


def _compare(trial, engine):
    _check(isinstance(trial, site_trial.Trial), "expected a registered site trial")
    root = trial.root
    checks = read(root/"checks.json")

    def population(rows):
        return site_panel.population(rows, trial.prefix)

    def confirm():
        # collect itself authenticates the whole packet and checks the ranges.
        # Defer replaying the old grading until the new packet is available.
        _check(trial.register() == checks["registration"] and
               (root/"positions.yml").read_bytes() == trial.selector,
               "different contracts or rules")

    study = SimpleNamespace(observations=confirm, tasks=trial.tasks,
                            RULES=trial.rules, ROOT=root, QUEUE=trial.queue)
    rows = trial.tasks()
    packet, times = record_panel.collect(rows, population(rows), trial.rules, trial.queue,
                                         reuse=(study, population))
    packet_hash = atlas._hash(packet)
    scores = trial.score(packet)
    grade = atlas._hash(scores)
    answers = packet["answers"]
    changed = []
    if packet_hash == checks["raw"]:
        # The two canonical packets are identical. One replay verifies both,
        # including the independent queue, scoring logic and the layer bytes.
        _check(grade == checks["scores"] and trial.layer(scores) == (root/"layer.json").read_bytes(),
               "changed grading")
    else:
        # Keep the complete independent baseline replay for a changed engine.
        trial.observations()
        prior = branch_probe.load(root/"replies.json.gz", checks["raw"])
        old = prior["answers"]
        _check(old.keys() == answers.keys() and prior["hits"] == packet["hits"], "changed selection")
        changed = sorted(k for k in answers if atlas._hash(old[k]) != atlas._hash(answers[k]))
    _check(read(root/"checks.json") == checks, "reference changed while rechecking")
    return dict(engine=engine, referenceEngine=checks["engine"], answers=len(answers), changed=len(changed),
                firstChanges=changed[:5], raw=packet_hash, scores=grade, timesNs=times,
                identical=packet_hash == checks["raw"] and grade == checks["scores"] and not changed)


def compare_many(trials):
    """One interpreter and one engine identity check for the complete batch."""
    engine = engine_digest()
    results = {}
    for name, trial in trials:
        _check(name not in results, "duplicate study")
        results[name] = _compare(trial, engine)
    _check(results, "expected at least one study")
    _check(engine_digest() == engine, "engine changed while rechecking")
    return results


def compare(trial):
    return compare_many([("trial", trial)])["trial"]


def summary(results):
    changed = {name:dict(count=r["changed"], first=r["firstChanges"])
               for name, r in results.items() if not r["identical"]}
    return dict(studies=len(results), answers=sum(r["answers"] for r in results.values()),
                changed=changed, identical=not changed)


def main(argv=None):
    from argparse import ArgumentParser
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("modules", nargs="+", help="registered study names in evaluation.quality")
    parser.add_argument("--brief", action="store_true", help="show only totals and changed groups")
    args = parser.parse_args(argv)
    if (len(set(args.modules)) != len(args.modules) or
            any(not name.isidentifier() or name.startswith("_") for name in args.modules)):
        parser.error("expected distinct study module names")
    start = perf_counter_ns()
    results = compare_many((name, import_module("." + name, __package__).trial) for name in args.modules)
    if args.brief:
        output = dict(summary(results), elapsedMs=round((perf_counter_ns()-start)/1e6, 1))
    else:
        output = results[args.modules[0]] if len(results) == 1 else results
    print(json.dumps(output, sort_keys=True, separators=(",", ":")))
    return 0 if all(r["identical"] for r in results.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
