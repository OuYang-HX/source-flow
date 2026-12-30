"""Post-freeze replay of Java storage, closed calls, completion and Rust events.

Only the held-out arithmetic split was blinded to the engine developer.
Replaying it here reproduces that measurement. It is now a public regression.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
from time import perf_counter_ns

from jstring import Inspector
from evaluation.cwe.replay import engine_digest
from . import (classroom_positions, completion_order, int_summaries, integer_crosscheck,
               integer_observations, rust_events, storage_examples, storage_oracle)
from .replay import _check, _json, _write
from .structural import _save, _sha

LOCK = "cfee2faf2e6c816cc17d53ff956ed357467b7d93a4417356ca6c561f1c3b227e"


def registration():
    root = Path(__file__).parent
    raw = (root/"storage_lock.json").read_bytes()
    _check(_sha(raw) == LOCK, "storage preregistration changed")
    lock = json.loads(raw)
    candidate = lock["candidate"]
    _check(_sha(_json(candidate)) == lock["registrationSha256"] and
           _sha(_json(lock["plan"])) == candidate["plan"], "initial registration changed")
    for name, digest in candidate["inputs"].items():
        _check(_sha((root/(name+".py")).read_text(encoding="utf-8").encode()) == digest, "changed "+name)
    _check(_sha(bytes.fromhex(lock["drawHex"])) == storage_oracle.DRAW == candidate["draw"],
           "changed partition")
    _check(storage_examples.manifest() == candidate["examples"], "updated classroom contracts")
    _check(integer_crosscheck.manifest() == candidate["cross"], "updated cross-product audit")
    return lock


def _storage(out, lock, reference, timings):
    result = {}
    splits = storage_oracle._partition(bytes.fromhex(lock["drawHex"]))
    for split, (queries, labels) in splits.items():
        storage_oracle._check_split(split, queries, labels)
        storage_oracle._syntax(queries)
        reply = integer_observations.predict(queries, split, baseline=reference)
        other = integer_observations.predict(queries, split, baseline=reference, reverse=True)
        timings[split] = [packet.pop("times") for packet in (reply, other)]
        _check(other == dict(reply, reverse=True) and reply["engineSha256"] == engine_digest(),
               "storage replay order")
        packet = _save(out, split, reply)
        grades = storage_oracle.score(queries, labels, packet, split)
        _save(out, split+"-score", grades)
        result[split] = {k: grades[k] for k in ("denominator", "gradesSha256", "observationsSha256")}
        result[split].update(state=grades["counts"]["state/all"], constraints=grades["counts"]["constraints/all"])
    return result


def _public_summary(query, row):
    # Some type-level tests deliberately use nodes from the wrong tree or
    # tuple/list distinctions which cannot be expressed through JSON.
    if query["policy"] != "ordinary":
        _check(not row["fact"]["complete"], "unsupported binding accepted")
        return "typed-only"
    if "missing" in row:
        return "no-selection"
    file = query["file"]
    view = Inspector({file: query["source"]})
    before = view.at(file, **query["target"], facts="int_summaries")
    try:
        item = view.assess(file, **query["target"], fact="int_summaries",
                           contract={"intervals": query["intervals"]})["facts"]["int_summaries"]
    except ValueError as exc:
        _check(not row["fact"]["complete"], "contract rejection on a modeled query")
        return "rejected/"+str(exc)
    _check(not before["facts"]["int_summaries"]["complete"] and
           view.at(file, **query["target"], facts="int_summaries") == before, "retained a domain")
    _check(_json(item) == _json(row["fact"]), "summary access mismatch")
    return "public"


def _formulas(out, times):
    inputs, labels = int_summaries.freeze()
    ledger, times["int_summaries"] = int_summaries.predict(inputs, False)
    scores = int_summaries.score(labels, ledger)
    access = [_public_summary(q, a) for q, a in zip(inputs, ledger["rows"], strict=True)]
    _save(out, "int_summaries-access", access)
    for row in ledger["rows"]:
        if "fact" in row:
            _check(row.pop("repeat") == row["fact"], "changed summary repeat")
    saved = _save(out, "int_summaries", ledger)
    for row in saved["rows"]:
        if "fact" in row:
            row["repeat"] = row["fact"]
    _check(int_summaries.score(labels, saved) == scores, "changed formula grade")
    return dict(score=scores, access=Counter(access))


def _completion(out, times):
    one = completion_order.measure()
    two = completion_order.measure(reverse=True)
    times["completion_order"] = [k.pop("timesMs") for k in (one, two)]
    _check(_json(dict(one, reverse=True)) == _json(two), "changed completion path")
    saved = _save(out, "completion_order", one)
    _check(completion_order._digest([saved["rows"], saved["history"]]) == saved["responseSha256"],
           "changed completion answers")
    return {k: saved[k] for k in ("counts", "historyGrades", "unchanged", "equivalent", "responseSha256")}


def _transfer(out):
    queries, labels = storage_examples.freeze()
    population, rules = storage_examples.population(queries), storage_examples.SELECTORS
    hits = _save(out, "positions", classroom_positions.collect(population, rules))
    (out/"positions.yml").write_bytes(classroom_positions.render(rules))
    selections, reached = classroom_positions.account(population, rules, hits)
    answers = storage_examples.predict(queries)
    _check(answers == storage_examples.predict(queries, reverse=True), "affected by query order")
    saved = _save(out, "examples", answers)
    grades = Counter()
    for q, label, item in zip(queries, labels, saved, strict=True):
        grade, _ = storage_examples.judge(q, label, item)
        grades[grade if q["id"] in reached else "missing-anchor"] += 1
    return dict(positions=selections, grades=grades)


def run(out, *, reference=False):
    out = Path(out)
    _check(not out.exists() or not any(out.iterdir()), "use a new output directory")
    out.mkdir(parents=True, exist_ok=True)
    engine, lock = engine_digest(), registration()
    _check(not reference or engine == storage_oracle.BASELINE, "unexpected baseline")
    times = {}
    started = perf_counter_ns()
    panels = _storage(out, lock, reference, times)
    queries, labels = integer_crosscheck.cases()
    response = integer_crosscheck.observe(queries, legacy=reference)
    _check(response == integer_crosscheck.observe(queries, legacy=reference, reverse=True),
           "crosscheck ordering")
    panels["cross"] = integer_crosscheck.score(labels, _save(out, "cross", response))
    events = rust_events.run()
    _check(events == rust_events.run(reverse=True), "event order dependence")
    _save(out, "rust_events", events)
    panels["rust_events"] = {k: events[k] for k in ("totals", "rowsSha256")}
    if not reference:
        panels["int_summaries"] = _formulas(out, times)
        panels["completion_order"] = _completion(out, times)
        panels["examples"] = _transfer(out)
    times["totalNs"] = perf_counter_ns()-started
    _check(engine_digest() == engine and registration() == lock, "changed engine or tests")
    result = dict(schema=1, engineSha256=engine, reference=reference, lock=LOCK, panels=panels,
                  evidence={p.name: _sha(p.read_bytes()) for p in sorted(out.iterdir())})
    _write(out, "measurements", times)
    _write(out, "summary", result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--reference", action="store_true")
    args = parser.parse_args()
    print(_json(run(**vars(args))).decode().strip())
