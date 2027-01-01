"""Two labelled syntax measures and a replay of existing paired decisions."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
from time import perf_counter_ns

from jstring import Inspector, Request
from jstring.review_context import context_json
from evaluation.cwe.replay import engine_digest
from . import atlas, branch_probe, finite_positions as positions, measure_cases
from .replay import _check
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "measure"
FACT = "source_complexity"
FUNCTIONS = dict(java="method_declaration", py="function_definition", c="function_definition",
                 cpp="function_definition", rs="function_item", sql="case")
METRICS = {"cyclomatic": 1121, "halstead-volume": 1122}
QUEUES = {
    "boolean-change": ("operands", "layer", "e92016e642a793a4844dbe66448228ff3226f64311d8c717eb23f4c5edc58874"),
    "text-change": ("paired", "swatches", "85b18435c8f60460bbfc747e77848d3c3cd1a3944982e48e6347876385f28d6d"),
}


def panel(metric):
    rows = {}
    inputs, kinds = {}, {}
    for c in measure_cases.cases():
        if c["metric"] != metric:
            continue
        ext = c["file"].split(".")[-1]
        label = f"observe-{METRICS[metric]}-{ext}"
        kinds[label] = (FUNCTIONS.get(ext, "function_declaration") if metric == "cyclomatic"
                        else "binary_operator" if ext == "py" else "binary_expression")
        key = c["id"]
        _check(key not in rows, "duplicate question")
        rows[key] = c
        inputs[key + "." + ext] = (key, c["source"], [[label, c["start"], c["end"]]])
    _check(len(rows) == 176 and len(kinds) == 11, "changed question set")
    return rows, inputs, kinds


def register():
    info = {}
    for metric in METRICS:
        rows, population, kinds = panel(metric)
        info[metric] = dict(cases=atlas._hash(rows), **positions.inventory(population, kinds))
    return dict(panels=info, queues={k: v[-1] for k, v in QUEUES.items()},
                scripts={path.name: digest(path) for path in
                         (Path(__file__), Path(measure_cases.__file__), Path(positions.__file__))})


def _answer(c):
    view = Inspector({c["file"]: c["source"].encode()})
    options = dict(metric=c["metric"], maximum=c["maximum"])
    return view.decide(Request(c["file"], c["start"], c["end"], FACT, options)).to_dict()


def _read(c, decision):
    answer = decision["answer"]
    if answer is None:
        _check(decision["reason"] != "solved", "missing solved result")
        return None
    _check(answer["file"] == c["file"] and answer["language"] == c["language"]
           and answer["byteOffset"] == dict(start=c["start"], end=c["end"])
           and set(answer["facts"]) == {FACT}, "misplaced answer")
    fact = answer["facts"][FACT]
    if decision["reason"] != "solved":
        _check(fact["complete"] is False, "unexpected result for refusal")
        return None
    _check(fact["complete"] is True and fact["kind"] == "source-complexity" and not fact["reasons"]
           and fact["metric"] == c["metric"] and fact["maximum"] == c["maximum"]
           and fact["comparison"] in {"over-limit", "within-limit"} and fact["assumptions"],
           "malformed metric")
    return fact


def _matrix(actual, sent):
    return ("tp" if sent else "fn") if actual else ("fp" if sent else "tn")


def grade(c, present, fact):
    row = Counter(inputs=1, reached=int(present), missing=int(not present))
    predicted = None if fact is None else fact["comparison"]
    sent = present and predicted != "within-limit"
    row.update(baseline=int(present), selected=int(sent), refused=int(present and fact is None))
    if c["group"] == "protection":
        row.update(guards=1, guardFailures=int(not sent or predicted is not None))
    else:
        positive = c["expected"] == "over-limit"
        exact = predicted == c["expected"] and all(
            type(fact.get(k)) is int and fact[k] == value for k, value in c["counts"].items())
        row.update(regular=1, exact=int(exact), wrong=int(fact is not None and not exact),
                   unknown=int(fact is None))
        row["baseline_" + _matrix(positive, present)] += 1
        row[_matrix(positive, sent)] += 1
    return row


def _summarize(cases, result):
    total, by_split, by_cell = Counter(), {}, {}
    for key, c in cases.items():
        count = result(key, c)
        total.update(count)
        by_split.setdefault(c["split"], Counter()).update(count)
        by_cell.setdefault(c["language"], {}).setdefault(c["split"], Counter()).update(count)
    return dict(total=total, splits=by_split, cells=by_cell)


def score(metric, packet):
    rows, inputs, kinds = panel(metric)
    scan, located = positions.account(inputs, kinds, packet["hits"])
    answers = packet["answers"]
    _check(set(answers) == located, "incomplete or extra decisions")
    reasons = Counter(v["reason"] for v in answers.values())

    def evaluate(key, c):
        fact = _read(c, answers[key]) if key in answers else None
        return grade(c, key in located, fact)

    return dict(scan=scan, reasons=reasons, **_summarize(rows, evaluate))


def queue_cases(name):
    from . import operands_probe, swatches_probe
    rows = operands_probe.boards("layer") if name == "boolean-change" else swatches_probe.boards()
    folder, group, raw = QUEUES[name]
    answers = branch_probe.load(ROOT.parent / folder / (group + ".json.gz"), raw)["answers"]
    cases = {c["id"]: c for c in rows}
    _check(len(cases) == len(rows) and cases.keys() == answers.keys(), "changed paired selection")
    return cases, {key: runs[-1] for key, runs in answers.items()}


def queue_score(name):
    cases, reports = queue_cases(name)

    def evaluate(key, c):
        report = reports[key]
        plain, filtered = context_json(report), context_json(report, queue=name)
        before, after = json.loads(plain), json.loads(filtered)
        _check(before["summary"] == after["summary"] == report["summary"]
               and len(before["items"]) == before["summary"]["needsReview"] == 1
               and not before["omitted"] and not after["omitted"]
               and (not after["items"] or after["items"] == before["items"]), "changed original vote")
        selected = bool(after["items"])
        _check(after["queue"] == dict(question=name, pending=1, selected=int(selected),
                                      deferred=int(not selected)), "wrong page accounting")
        row = Counter(inputs=1, baseline=1, selected=int(selected), deferred=int(not selected),
                      plainBytes=len(plain), queueBytes=len(filtered),
                      nonemptyBytes=len(filtered) if selected else 0)
        if c["group"] == "protection":
            row.update(guards=1, guardFailures=int(not selected))
        else:
            changed = c["expected"] != "equal"
            row["baseline_" + _matrix(changed, True)] += 1
            row[_matrix(changed, selected)] += 1
        return row

    return _summarize(cases, evaluate)


def capture(folder):
    folder.mkdir(parents=True, exist_ok=False)
    checks = dict(engine=engine_digest(), registration=register(), panels={}, queues={})
    for metric in METRICS:
        rows, inputs, kinds = panel(metric)
        (folder / (metric + ".yml")).write_bytes(positions.render(kinds))
        started = perf_counter_ns()
        hits = positions.collect(inputs, kinds)
        scanned = perf_counter_ns()
        _, located = positions.account(inputs, kinds, hits)
        started_query = perf_counter_ns()
        answers = {k: _answer(c) for k, c in rows.items() if k in located}
        ended = perf_counter_ns()
        packet = dict(hits=hits, answers=answers)
        data = score(metric, packet)
        checks["panels"][metric] = dict(raw=branch_probe.save(folder / (metric + ".json.gz"), packet),
                                         scores=atlas._hash(data), scanNs=scanned-started,
                                         queryNs=ended-started_query)
        print(metric, dict(data["total"]), dict(data["reasons"]))
    for question in QUEUES:
        info = queue_score(question)
        checks["queues"][question] = atlas._hash(info)
        print(question, dict(info["total"]))
    atlas._save(folder / "checks.json", checks)


def observations(folder=ROOT):
    checks = read(folder / "checks.json")
    _check(checks["registration"] == register(), "changed study")
    data = {}
    for metric in METRICS:
        info = checks["panels"][metric]
        _check((folder / (metric + ".yml")).read_bytes() == positions.render(panel(metric)[2]),
               "changed selector")
        packet = branch_probe.load(folder / (metric + ".json.gz"), info["raw"])
        scores = data[metric] = score(metric, packet)
        _check(atlas._hash(scores) == info["scores"], "changed grading")
    for question in QUEUES:
        summary = data[question] = queue_score(question)
        _check(atlas._hash(summary) == checks["queues"][question], "different queue")
    return data


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--capture", type=Path, help="fresh output folder for a new run")
    cli.add_argument("--verify", type=Path, default=ROOT, help="read saved observations")
    args = cli.parse_args()
    if args.capture:
        capture(args.capture)
    else:
        print(json.dumps(observations(args.verify), sort_keys=True))
