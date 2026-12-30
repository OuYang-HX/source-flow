"""Sealed classroom receiver-join panel. Collection uses only Inspector.at()."""
from __future__ import annotations

import argparse
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns

from . import receiver_sanity as metric
from .receiver_joins_cases import cases, encode


MANIFEST = "c92e464c4306df4ddaed6c940ee7847b1d08ca57cdaede4c612aafab6c2876b4"
METRIC = "3a6f31ee397534a76a4f7f9b7c4a6e7d8a97cbe83316faa7d99f62db2c52a20d"


def check(condition, why):
    if not condition:
        raise ValueError(why)


def digest(value):
    return sha256(encode(value)).hexdigest()


def panel():
    rows = cases()
    check(digest(rows) == MANIFEST, "changed receiver joins panel")
    check(sha256(Path(metric.__file__).read_bytes()).hexdigest() == METRIC, "changed shared scoring")
    return rows


def category(q):
    if q["policy"] != "finite":
        return q["policy"]
    n, k = len(q["targets"]), len(q["values"])
    if n == 1:
        return "one-target"
    if n == 2:
        return "two-targets-one-value" if k == 1 else "two-targets-two-values"
    return "more-targets"


def score(rows, answers):
    result = metric.score(rows, answers)
    seen = {}
    for row in rows:
        for q in row["queries"]:
            detail = result["details"][q["id"]]
            group = seen.setdefault(category(q), Counter())
            group[detail["status"]] += 1
            group["positions"] += 1
            if detail.get("withRuntimePositions"):
                group["runtimeExact"] += 1
    result["byTargetCount"] = seen
    return result


def measure(engine, reverse=False):
    import jstring
    root = Path(jstring.__file__).parent
    check(metric.engine_digest(root) == engine, "unexpected engine")
    rows = panel()
    answers, ns, changes = {}, {}, {}
    for row in rows[::-1] if reverse else rows:
        files = sorted(row["files"].items(), reverse=reverse)
        order = row["queries"][::-1] if reverse else row["queries"]
        start = perf_counter_ns()
        try:
            view = jstring.Inspector(dict(files))
        except Exception as exc:
            for q in order:
                answers[q["id"]] = dict(error=type(exc).__name__)
            continue
        setup = perf_counter_ns() - start

        def ask(question):
            loc = question["selection"]
            span = loc["byteOffset"]
            try:
                return view.at(loc["file"], span["start"], span["end"], facts="inferred_constraints")
            except Exception as exc:
                return dict(error=type(exc).__name__)

        pending = {}
        for i, question in enumerate(order):
            key = question["id"]
            start = perf_counter_ns()
            current = ask(question)
            ns[key] = dict(query=perf_counter_ns()-start, setup=setup if i==0 else None)
            pending[key] = current
            answers[key] = json.loads(encode(current))
        for question in order[::-1]:
            key = question["id"]
            start = perf_counter_ns()
            reply = ask(question)
            ns[key]["repeat"] = perf_counter_ns()-start
            if encode(reply) != encode(answers[key]):
                changes.setdefault(key, {})["repeat"] = reply
        for key, original in pending.items():
            if encode(original) != encode(answers[key]):
                changes.setdefault(key, {})["modified"] = original
    check(digest(rows) == MANIFEST and metric.engine_digest(root) == engine, "measurement changed")
    return dict(engine=engine, reverse=reverse, manifest=MANIFEST, scorer=METRIC, answers=answers,
                answerDigest=digest(answers), changes=changes, ns=ns, summaryNs=metric.time_summary(ns),
                scores=score(rows, answers))


def rescore(path):
    raw = Path(path).read_bytes()
    report = json.loads(gzip.decompress(raw) if raw.startswith(b"\x1f\x8b") else raw)
    check(report["manifest"] == MANIFEST and report["scorer"] == METRIC, "panel mismatch")
    check(report["answerDigest"] == digest(report["answers"]), "changed answers")
    check(report["summaryNs"] == metric.time_summary(report["ns"]), "timing mismatch")
    rows = panel()
    check(set(report["answers"]) == {q["id"] for row in rows for q in row["queries"]}, "missing IDs")
    check(encode(report["scores"]) == encode(score(rows, report["answers"])), "changed grades")
    return report


def main():
    cmd = argparse.ArgumentParser(description=__doc__)
    cmd.add_argument("--rescore", type=Path)
    cmd.add_argument("--engine")
    cmd.add_argument("--reverse", action="store_true")
    cmd.add_argument("--out", type=Path)
    args = cmd.parse_args()
    if args.rescore:
        result = rescore(args.rescore)
    elif args.engine and args.out:
        result = measure(args.engine, args.reverse)
        with args.out.open("xb") as file:
            file.write(encode(result))
    elif not (args.engine or args.out or args.reverse):
        rows = panel()
        print(MANIFEST, len(rows), sum(len(row["queries"]) for row in rows))
        return
    else:
        cmd.error("measurement requires a digest and a new output file")
    print(json.dumps(dict(engine=result["engine"], reverse=result["reverse"], digest=result["answerDigest"],
                          changes=len(result["changes"]), totals=result["scores"]["totals"],
                          ns=result["summaryNs"]), sort_keys=True))


if __name__ == "__main__":
    main()
