"""Immutable source-only replays for explicit contracts and structural facts.

No analyzed program is imported, compiled or run. Frozen lower-level evaluators
also exercise intentionally invalid nodes which the public API cannot create.
Each normal query is checked again at the public API boundary.
"""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns

from jstring import Inspector
from evaluation.cwe.replay import engine_digest
from . import (api_contracts, array_ownership, boxing, comparison_methods, data_models, declared_truth,
               discarded, extra_conditions, invocations, number_formats, path_counts, record_comparison,
               serial_fields, sql_indexes)
from .replay import _check, _json, _write

CONTROL = Path(__file__).resolve().parent / "controls" / "structural"
PROTOCOL = "2e797ec6988a8d0183ba14728b645bfbd143fb98844c5cb4eb80c7d9be81db0b"
HISTORY = {
    "original-scores": "757c814c1e80ca41526736338cb9ad5913caf6b687e5b850d7d699dc6c8170ac",
    "first-scores": "106e85a13ec8d2cad92ff71fa19c839b588679e4980480a3157290bb6b0092e3",
    "first-lint-scores": "77dc2d125e098af17938e8b60d474151853da8c345ed20d408a3e021054dc0c6",
    "first-boundaries": "4c74d6b2523bf38c88f456908c567a7111ef0fe35da2e138ec4dcada0f661808",
}
_SPLIT = (serial_fields, comparison_methods, discarded, sql_indexes, record_comparison)
_MEASURE = (boxing, path_counts, number_formats, data_models)
_MODULES = {m.__name__.split(".")[-1]: m for m in
            (*_SPLIT, *_MEASURE, invocations, api_contracts, array_ownership, declared_truth)}


def _sha(data):
    return sha256(data).hexdigest()


def _checked(name, expected):
    data = (CONTROL / (name + ".json")).read_bytes()
    _check(_sha(data) == expected, f"changed control {name}")
    return json.loads(data)


def manifest():
    data = _checked("protocol17", PROTOCOL)
    plan = _checked("design", data["design"])["policy"]
    _check(_MODULES.keys() == plan.keys() == data["suites"].keys(), "inconsistent structural panels")
    return plan, data["suites"]


def selected(key, lock):
    m = _MODULES[key]
    _check(_sha(Path(m.__file__).read_text(encoding="utf-8").encode()) == lock["protocol"],
           "changed scorer for " + key)
    if hasattr(m, "freeze"):
        inputs, labels = m.freeze()
        _check(m.digest(inputs) == lock["inputs"] and m.digest(labels) == lock["labels"]
               and len(inputs) == len(labels) == lock["sites"], "changed input or labels for " + key)
        return inputs, labels
    rows = list(m.cases())
    _check(len(rows) == lock["sites"] and _sha(_json(rows)) == lock["sha256"],
           "changed exercise for " + key)
    return rows


def _save(out, name, data):
    raw = json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    (out / (name + ".json")).write_bytes((raw + "\n").encode())
    return json.loads(raw)


def _span(ref):
    return {k: ref[k] for k in ("start", "end")}


def _public(key, file, sources, span, contract=None):
    view = Inspector(sources)
    q = file, *span
    if contract is None:
        return view.at(*q, facts=key)["facts"][key]
    before = view.at(*q, facts=key)
    fact = view.assess(*q, fact=key, contract=contract)["facts"][key]
    _check(view.at(*q, facts=key) == before, "project requirement contaminated source cache")
    return fact


def _split_query(key, x):
    file = x["file"]
    policy = x.get("contract")
    req = None
    if key == "sql_indexes":
        if x["binding"] != "same":
            return "direct-only", None
        if policy is not None:
            req = dict(zip(("rows", "largeAt", "maxExplicit"), policy, strict=True))
    elif key in {"comparison_methods", "record_comparison"}:
        if policy not in {"bound", "absent"}:
            return "direct-only", None
        if policy == "bound":
            req = {"persistent": True}
            if key == "record_comparison":
                req = dict(record=dict(zip(("start", "end"), x["record"], strict=True)),
                           allComponents=True, nonNull=True)
    try:
        return "public", _public(key, file, {file: x["source"]}, x["span"], req)
    except ValueError:
        if key == "sql_indexes" and policy is not None and (
                not all(type(v) is int and 0 <= v < 2 ** 53 for v in policy) or not policy[1]):
            return "invalid-input", None
        raise


def _paired(out, key, m, frozen):
    inputs, labels = frozen
    packet, _ = m.predict(inputs)
    scores = m.score(labels, _save(out, key, packet))
    states, modes = Counter(), Counter()
    for q, pred, grade in zip(inputs, packet["rows"], scores["rows"], strict=True):
        state = grade.get("outcome", grade.get("result"))
        states[state] += 1
        flag, fact = _split_query(key, q)
        if "missing" in pred:
            flag = "unavailable"
            _check(fact is None or not fact["complete"], "direction attached to missing source range")
        elif flag == "public":
            _check(fact == pred["answer"], f"inconsistent public {key} at {q['id']}")
        else:
            _check(state == "protected", "unavailable control produced a direction")
        modes[flag] += 1
    _save(out, key + "-score", scores)
    return dict(outcomes=states, access=modes)


def _api(spec):
    if spec is None:
        return None
    def ref(x):
        return dict(file=x["file"], **_span(x))
    if "blocked" in spec:
        return dict(complete=spec["complete"], blocked=[ref(x) for x in spec["blocked"]])
    rows = [dict(**ref(r["declaration"]), version=r["version"], present=r["present"]) for r in spec["rows"]]
    return dict(complete=spec["complete"], targets=spec["targets"], rows=rows)


def _references(out, key, m, rows):
    if m is array_ownership:
        data = m.run()
    else:
        data = m.run("public" if m is invocations else "candidate")
    data.pop("elapsedMs")
    grade = Counter()
    for case, row in zip(rows, data["rows"], strict=True):
        _check(row["key"] == case["key"], "changed site identity")
        if m is api_contracts:
            loc = case["position"]
            item = _public(key, loc["file"], case["files"], (loc["start"], loc["end"]),
                           _api(case["contract"]))
            _check(row["fact"] == item, "mismatched declaration observation")
            state = row["grade"]
        elif m is invocations:
            cap = case["budget"]
            question = dict(maximum=cap) if cap is not None else None
            file = case["file"]
            item = _public(key, file, {file: case["source"]}, (case["start"], case["end"]), question)
            policy = item.pop("comparison", None)
            _check(item == row["fact"] and policy == (row["policy"] + "-limit" if
                   row["policy"] in {"over", "within", "crosses"} else None), "mismatched invocation range")
            row["comparison"] = policy
            state = row["result"]
        else:
            file = case["file"]
            span = case["site"]["start"], case["site"]["end"]
            req = dict(source=_span(case["parameter"] or case["field"]))
            _check(row["facts"] == _public(key, file, {file: case["source"]}, span)
                   and row["comparison"] == _public(key, file, {file: case["source"]}, span, req),
                   "mismatched copy or reference proof")
            state = row["contract"]
        grade[state] += 1
    _save(out, key, data)
    return dict(outcomes=grade, access={"public": len(rows)})


def _measure(out, key, m, rows, plan):
    result = m.run("measure", rows)
    timing = result.pop("timing")
    baseline = m.run("baseline", rows)
    baseline.pop("timing")
    # Original measurement paths must be unchanged even when they answer a
    # different question (cyclomatic complexity vs enumerating structural paths).
    field = {path_counts: "graphSha256", boxing: "symbolsSha256"}.get(m, "baselineSha256")
    _check(result[field] == baseline[field], "changed original observation")
    _save(out, key + "-original", baseline)
    _save(out, key, result)
    grades, selection = Counter(), []
    for case, row in zip(rows, result["answers"], strict=True):
        file, src, start, end = case["query"]
        span = (start, end)
        if m in (boxing, path_counts):
            answer = _public(key, file, {file: src}, span, plan)
            seen = row["sites" if m is boxing else "values"]
            if seen is not None:
                _check(answer["complete"] and answer["count"] == (len(seen) if m is boxing else seen["count"]),
                       "mismatched public count")
            else:
                _check(not answer["complete"], "unknown measurement gave a count")
            matched = seen == case["labels"] and row["checks"] == [label for _, label in case["limits"]]
            selection.append(answer.get("comparison"))
            protected = case["labels"] is None
        else:
            matched = row["checks"] == case["checks"]
            if m is number_formats:
                matched &= case["labels"] == row["labels"]
                protected = case["labels"]["status"] == "unknown"
                question = dict(expected=case["checks"][0][0]) if case["checks"] else None
            else:
                protected = case["checks"][0][1] == "unknown"
                question = dict(models=case["checks"][0][0])
            answer = _public(key, file, {file: src}, span, question)
            seen = row["checks"][0][-1 if m is number_formats else 1] if row["checks"] else None
            _check(answer.get("comparison") == seen, "mismatched public representation comparison")
            selection.append(seen)
        grades[("protected" if protected else "matched") if matched else "different"] += 1
    _save(out, key + "-selected", selection)
    return dict(outcomes=grades, access={"public": len(rows)}, comparisons=sum(len(r["checks"])
                                                                            for r in result["answers"])), timing


def _declared(out, frozen):
    inputs, labels = frozen
    m = declared_truth
    before, first = (_checked(k, HISTORY[k]) for k in ("original-scores", "first-scores"))
    pkt = _save(out, "declared_truth", m._query(inputs, Inspector))
    score = _save(out, "declared_truth-score", m.score(inputs, labels, pkt))
    changes = Counter()
    for a, b, c in zip(before["rows"], first["rows"], score["rows"], strict=True):
        _check(a["id"] == b["id"] == c["id"] and a["basis"] == b["basis"] == c["basis"],
               "changed position or label")
        changes["/".join((c["basis"], a["outcome"], b["outcome"], c["outcome"]))] += 1
    extra, comparisons = [], Counter()
    for key, sample, expected, prior in _checked("first-boundaries", HISTORY["first-boundaries"]):
        a, b, c = sample.split("§")
        item = _public("declared_truth", "x.ts", {"x.ts": a+b+c}, (len(a.encode()), len((a+b).encode())))
        old, new = prior.get("verdict", "unknown"), item.get("verdict", "unknown")
        comparisons["/".join((expected, old, new))] += 1
        extra.append(dict(label=key, expected=expected, original=old, actual=new, response=item))
    _save(out, "declaration-boundaries", extra)
    return dict(outcomes=Counter(r["outcome"] for r in score["rows"]), transitions=changes,
                addedControls=comparisons, access=dict(public=len(inputs)))


class _Declared:
    # Only translate the fact key for the unmodified upstream scorer. A
    # declaration-dependent answer belongs in 'other', never 'plain'.
    def __init__(self, sources):
        self.view = Inspector(sources)

    def at(self, *args, facts):
        data = self.view.at(*args, facts="declared_truth")
        data["facts"]["truth"] = data["facts"].pop("declared_truth")
        return data


def _sites(report):
    return [s for c in report["cases"] for s in c["sites"]]


def _upstream(out, folder):
    m = extra_conditions
    m._checked(folder/"LICENSE", m.LICENSE)
    inputs, labels = m.inventory(m._checked(folder/m.FIXTURE, m.SOURCE))
    _check(m._digest(m.encode(inputs)) == m.INPUTS and m._digest(m.encode(labels)) == m.LABELS,
           "unexpected upstream TypeScript inventory")
    first = _checked("first-lint-scores", HISTORY["first-lint-scores"])
    observations = {}
    for name, view in (("ordinary", Inspector), ("declared", _Declared)):
        packet = _save(out, "upstream-" + name, m._query(inputs, view))
        observations[name] = _save(out, "upstream-" + name + "-score", m.score(inputs, labels, packet))
    counts, transitions = Counter(), Counter()
    ordinary, typed = observations.values()
    for a, b, c in zip(_sites(ordinary), _sites(first), _sites(typed), strict=True):
        _check(a["id"] == b["id"] == c["id"] and a["group"] == b["group"] == c["group"],
               "unaligned upstream observations")
        group = c["group"]
        transition = "/".join((group, a["level"], b["level"], c["level"]))
        transitions[transition] += 1
        if a["verdict"] and c["verdict"] and a["verdict"] != c["verdict"]:
            counts[group + "/conflict"] += 1
        elif a["verdict"]:
            counts[group + "/ordinary/" + (a["relation"] or "-")] += 1
        elif c["verdict"]:
            counts[group + "/additional/" + (c["relation"] or "-")] += 1
        else:
            counts[group + "/unresolved"] += 1
    return dict(ordinary=ordinary["paired"], declared=typed["paired"], combined=counts,
                transitions=transitions, inventory=typed["inventory"])


def run(out, *, fixtures=None):
    out = Path(out)
    _check(not out.exists() or not any(out.iterdir()), "use a new output directory")
    out.mkdir(exist_ok=True, parents=True)
    digest = engine_digest()
    plan, locks = manifest()
    summary = dict(schema=1, engineSha256=digest, protocol=PROTOCOL, history=HISTORY,
                   sites=sum(spec["sites"] for spec in locks.values()), panels={})
    timings = {}
    for key, lock in sorted(locks.items()):
        module = _MODULES[key]
        examples = selected(key, lock)
        begin = perf_counter_ns()
        if module is declared_truth:
            record = _declared(out, examples)
        elif module in _SPLIT:
            record = _paired(out, key, module, examples)
        elif module in _MEASURE:
            record, timings[key+"Parts"] = _measure(out, key, module, examples, plan[key])
        else:
            record = _references(out, key, module, examples)
        timings[key] = perf_counter_ns() - begin
        _check(sum(record["outcomes"].values()) == lock["sites"] == sum(record["access"].values()),
               "lost observations for " + key)
        summary["panels"][key] = record
    if fixtures is not None:
        begin = perf_counter_ns()
        summary["typescript"] = _upstream(out, fixtures/"ts")
        timings["typescript"] = perf_counter_ns() - begin
    _check(engine_digest() == digest, "analyzer changed during structural replay")
    summary["evidence"] = {p.name: _sha(p.read_bytes()) for p in sorted(out.iterdir()) if p.is_file()}
    _write(out, "measurements", timings)
    _write(out, "summary", summary)
    return summary


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", required=True, type=Path)
    cli.add_argument("--fixtures", type=Path, help="directory containing locked ts fixtures")
    args = cli.parse_args()
    info = run(args.out, fixtures=args.fixtures)
    print(_json(info).decode().strip())
