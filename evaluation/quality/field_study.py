"""Two single-site observation panels, sharing the frozen binary grading protocol."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
from time import perf_counter_ns

from jstring import Inspector, Request
from evaluation.cwe.replay import engine_digest
from . import atlas, branch_probe, finite_positions as positions, instance_cases, measure_study as paired, range_cases
from .replay import _check
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "field"
MODELS = {
    "instance": (1082, "cpp", instance_cases, "receiver_identity", "receiver-identity", "same", "distinct"),
    "range": (1094, "sql", range_cases, "sql_indexes", "ordered-index-range", "over-limit", "within-limit"),
}


def panel(name):
    number, lang, mod, fact, _, yes, no = MODELS[name]
    key = f"observe-{number}-{lang}"
    rows, population = {}, {}
    for item in mod.cases():
        row = item.copy()
        q = row["id"]
        _check(q not in rows and row["language"] == lang, "wrong panel")
        options = (dict(model="cpp-this") if name == "instance" else
                   dict(access="ordered-range", minKey=0, maxKey=9, rowsPerTuple=2000, maximumRows=row["maximumRows"]))
        row.update(fact=fact, options=options)
        rows[q] = row
        population[q + "." + lang] = (q, row["source"], [[key, row["start"], row["end"]]])
    _check(Counter((r["split"], r["group"], r["expected"]) for r in rows.values()) ==
           {(split, group, label): n for split in ("calibration", "heldout")
            for group, label, n in (("regular", yes, 6), ("regular", no, 6), ("protection", "unknown", 4))},
           "changed denominator")
    return rows, population, {key: "identifier"}


def register():
    models = {}
    for name in MODELS:
        rows, inputs, kinds = panel(name)
        models[name] = dict(labels=atlas._hash(rows), **positions.inventory(inputs, kinds))
    modules = (instance_cases, range_cases, paired, positions)
    return dict(panels=models, scripts={p.name: digest(p) for p in
                (Path(__file__), *(Path(m.__file__) for m in modules))})


def _observe(c):
    request = Request(c["file"], c["start"], c["end"], c["fact"], c["options"])
    return Inspector({c["file"]: c["source"]}).decide(request).to_dict()


def judge(name, row, answer):
    _, _, _, key, kind, yes, no = MODELS[name]
    binary = {yes: "over-limit", no: "within-limit", "unknown": "unknown"}
    counts = {k: row[k] for k in ("rows", "visits") if k in row}
    reduced = dict(row, expected=binary[row["expected"]], counts=counts)
    result = None
    if answer is not None and answer["reason"] == "solved":
        payload = answer["answer"]
        _check(payload["file"] == row["file"] and payload["language"] == row["language"]
               and payload["byteOffset"] == dict(start=row["start"], end=row["end"])
               and set(payload["facts"]) == {key}, "wrong selection")
        actual = payload["facts"][key]
        _check(actual["kind"] == kind and actual["complete"] is True and not actual["reasons"]
               and actual["assumptions"] and actual["comparison"] in (yes, no) and actual["evidence"],
               "unsubstantiated conclusion")
        result = dict(actual, comparison=binary[actual["comparison"]])
    stats = paired.grade(reduced, answer is not None, result)
    if answer is not None and answer["reason"] not in {"solved", "unsupported", "exhausted", "indeterminate"}:
        stats["invalid"] += 1
        if row["group"] == "protection":
            stats["guardFailures"] = 1
    return stats


def score(name, packet):
    rows, inputs, kinds = panel(name)
    scan, reached = positions.account(inputs, kinds, packet["hits"])
    answers = packet["answers"]
    _check(set(answers) == reached, "missing answers")
    summary = paired._summarize(rows, lambda k, c: judge(name, c, answers.get(k)))
    return dict(summary, scan=scan, reasons=Counter(r["reason"] for r in answers.values()))


def capture(folder):
    folder.mkdir(parents=True, exist_ok=False)
    checks = dict(engine=engine_digest(), registration=register(), panels={})
    for name in MODELS:
        rows, inputs, kinds = panel(name)
        (folder / (name + ".yml")).write_bytes(positions.render(kinds))
        hits = positions.collect(inputs, kinds)
        _, reached = positions.account(inputs, kinds, hits)
        start = perf_counter_ns()
        answers = {k: _observe(c) for k, c in rows.items() if k in reached}
        elapsed = perf_counter_ns() - start
        packet = dict(hits=hits, answers=answers)
        data = score(name, packet)
        checks["panels"][name] = dict(raw=branch_probe.save(folder / (name + ".json.gz"), packet),
                                      scores=atlas._hash(data), queryNs=elapsed)
        print(name, dict(data["total"]), dict(data["reasons"]))
    atlas._save(folder / "checks.json", checks)


def observations(folder=ROOT):
    checks = read(folder / "checks.json")
    _check(checks["registration"] == register(), "changed study")
    scores = {}
    for name in MODELS:
        receipt = checks["panels"][name]
        _check((folder / (name + ".yml")).read_bytes() == positions.render(panel(name)[2]), "changed locator")
        packet = branch_probe.load(folder / (name + ".json.gz"), receipt["raw"])
        scores[name] = score(name, packet)
        _check(atlas._hash(scores[name]) == receipt["scores"], "changed grading")
    return scores


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--capture", type=Path)
    cli.add_argument("--verify", type=Path, default=ROOT)
    args = cli.parse_args()
    if args.capture:
        capture(args.capture)
    else:
        print(json.dumps(observations(args.verify), sort_keys=True))
