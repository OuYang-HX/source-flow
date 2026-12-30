"""Replay the registered Boolean partition, argument order and event panels.

The independent split was released after the engine freeze and is now public.
All answers and first scores remain reproducible, including overclaims.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
from time import perf_counter_ns

from jstring import Inspector
from evaluation.cwe.replay import engine_digest, protocol
from . import (classroom_positions, evaluation_order, event_balance, guarded_events,
               ledger_examples, partition_oracle, review_dependencies, storage, storage_oracle)
from .replay import _check, _json, _write
from .structural import _save, _sha

LOCK = "c507638c7873439a96fa6a32c78915500b6f15fdb54f18bca2e6b0b860d668e4"


def registration():
    root = Path(__file__).parent
    raw = (root/"partitions_lock.json").read_bytes()
    _check(_sha(raw) == LOCK, "changed partition registration")
    lock = json.loads(raw)
    candidate, split = lock["candidate"], lock["split"]
    _check(_sha(_json(candidate)) == lock["registrationSha256"] and
           partition_oracle.digest(lock["seed"]) == split["commitment"] == candidate["blind"]["splitCommitment"]
           and candidate["blind"]["adapter"] == split["script"], "changed independent split")
    for name, digest in dict(candidate["checks"], partition_oracle=split["script"]).items():
        _check(_sha((root/(name+".py")).read_text(encoding="utf-8").encode()) == digest, "changed "+name)
    _check(candidate["classroom"] == ledger_examples.manifest() and candidate["protocol"] == protocol() and
           candidate["supplemental"] == [_sha(_json(x)) for x in evaluation_order.freeze()],
           "changed supplemental population")
    return lock


def groups(lock):
    for name, rows in partition_oracle.split(lock["seed"]).items():
        queries, labels = map(list, zip(*rows, strict=True))
        ref = dict(questions=partition_oracle.digest(queries), labels=labels)
        manifest = dict(questions=ref["questions"], labels=partition_oracle.digest(ref),
                        **partition_oracle._denominator(labels))
        _check(manifest == lock["split"]["splits"][name], "changed assessment group")
        yield name, queries, ref


def _blind(out, lock, reference, times):
    panels = {}
    keys = "integer_state,integer_constraints" if reference else ",".join(lock["candidate"]["views"])
    for name, queries, ref in groups(lock):
        one, forward = partition_oracle.run(queries, keys)
        two, reverse = partition_oracle.run(queries, keys, reverse=True)
        times[name] = [forward, reverse]
        _check(one == two and one["engine"] == engine_digest(), "unstable partition results")
        score = partition_oracle.score(ref, one)
        for row in one["rows"]:
            _check(row.pop("repeat") == row["first"], "inconsistent repeat")
        saved = _save(out, name, one)
        for row in saved["rows"]:
            row["repeat"] = row["first"]
        _check(partition_oracle.score(ref, saved) == score, "changed partition scores")
        _save(out, name+"-score", score)
        panels[name] = dict(denominators=score["denominators"], totals=score["totals"],
                            unstable=score["unstable"])
    return panels


class _Prior:
    """Translate just the two outer fact names for the frozen storage observer."""
    def __init__(self, sources):
        self.view = Inspector(sources)

    def at(self, file, start, end, *, facts):
        _check(facts == "state,constraints", "unexpected historical adapter")
        item = self.view.at(file, start, end, facts="partition_state,partition_constraints")
        return dict(item, facts={k.removeprefix("partition_"): v for k, v in item["facts"].items()})


def _storage(out, times):
    result = {}
    seed = bytes.fromhex(storage.registration()["drawHex"])
    for key, (queries, labels) in storage_oracle._partition(seed).items():
        elapsed = defaultdict(list)
        rows = [storage_oracle._observe(_Prior, q, elapsed) for q in queries]
        other = [storage_oracle._observe(_Prior, q, elapsed) for q in reversed(queries)]
        _check(rows == other[::-1] and not any("problem" in r for r in rows), "storage replay changed")
        times["storage-"+key] = {k: storage_oracle._time(v) for k, v in elapsed.items()}
        packet = dict(split=key, queriesSha256=storage_oracle._digest(queries), engineSha256=engine_digest(),
                      observationsSha256=storage_oracle._digest(rows), reverse=False, rows=rows)
        saved = _save(out, "storage-"+key, packet)
        grades = storage_oracle.score(queries, labels, saved, key)
        _save(out, "storage-"+key+"-score", grades)
        result[key] = {k: grades["counts"][k+"/all"] for k in ("state", "constraints")}
    return result


def _events(out, times):
    one = guarded_events.measure()
    two = guarded_events.measure(reverse=True)
    times["guards"] = [r.pop("timesMs") for r in (one, two)]
    _check(_json(dict(one, reverse=True)) == _json(two) and one["engineSha256"] == engine_digest(),
           "guarded event order")
    guarded = _save(out, "guards", one)
    _check(guarded_events._digest([guarded["rows"], guarded["history"]]) == guarded["responseSha256"],
           "changed guarded results")
    answers = event_balance.run("public")
    _check(answers == event_balance.run("public", reverse=True), "balance order")
    balance = _save(out, "balance", answers)
    return dict(guarded={k: guarded[k] for k in ("grades", "historyGrades", "unchanged", "equivalent")},
                balance=balance["totals"])


def _dependencies(out):
    queries, labels = review_dependencies.freeze()
    answers, _ = review_dependencies.observe(queries)
    scores = review_dependencies.score(labels, answers)
    for row in answers["rows"]:
        _check(row["full"].pop("report") == row["incremental"]["report"], "inconsistent edit report")
    stored = _save(out, "edits", answers)
    for row in stored["rows"]:
        row["full"]["report"] = row["incremental"]["report"]
    _check(_json(review_dependencies.score(labels, stored)) == _json(scores), "changed edit grades")
    _save(out, "edits-score", scores)
    return {k: scores[k] for k in ("total", "comparison", "requests", "rechecks")}


def _examples(out):
    inputs, labels = ledger_examples.freeze()
    rules = ledger_examples.SELECTORS
    population = ledger_examples.population(inputs)
    hits = _save(out, "positions", classroom_positions.collect(population, rules))
    (out/"positions.yml").write_bytes(classroom_positions.render(rules))
    counts, reached = classroom_positions.account(population, rules, hits)
    rows = ledger_examples.predict(inputs)
    _check(rows == ledger_examples.predict(inputs, reverse=True), "changed ledger order")
    saved = _save(out, "examples", rows)
    grades = Counter()
    for q, label, r in zip(inputs, labels, saved, strict=True):
        grade, _ = ledger_examples.judge(q, label, r)
        grades[grade if q["id"] in reached else "missing-anchor"] += 1
    return dict(positions=counts, grades=grades)


def run(out, *, reference=False):
    out = Path(out)
    _check(not out.exists() or not any(out.iterdir()), "use an empty destination")
    out.mkdir(parents=True, exist_ok=True)
    engine, lock = engine_digest(), registration()
    _check(not reference or engine == lock["candidate"]["comparison"], "unexpected reference engine")
    started = perf_counter_ns()
    times = {}
    panels = _blind(out, lock, reference, times)
    inputs, labels = evaluation_order.freeze()
    mode = "integer" if reference else "partition"
    results = evaluation_order.measure(inputs, name=mode)
    _check(results == evaluation_order.measure(inputs, name=mode, reverse=True), "inconsistent order answers")
    panels["order"] = evaluation_order.grade(labels, _save(out, "order", results))
    if not reference:
        panels["prior"] = _storage(out, times)
        panels.update(_events(out, times))
        panels["edits"] = _dependencies(out)
        panels["examples"] = _examples(out)
    times["totalNs"] = perf_counter_ns()-started
    _check(engine_digest() == engine and registration() == lock, "changes during replay")
    packet = dict(schema=1, engineSha256=engine, reference=reference, lock=LOCK, panels=panels,
                  evidence={p.name: _sha(p.read_bytes()) for p in sorted(out.iterdir())})
    _write(out, "measurements", times)
    _write(out, "summary", packet)
    return packet


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--reference", action="store_true")
    print(_json(run(**vars(parser.parse_args()))).decode().strip())
