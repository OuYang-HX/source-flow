"""Reproduce declaration, return identity, Python binding and object size grades.

Reads source as data. The Pylint directory must contain the registered tests
and license with their original byte representation. No source is run.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
from time import perf_counter_ns

from jstring import Inspector
from evaluation.cwe.replay import engine_digest
from . import (call_binding as calls, call_binding_targets as targets, java_access as java,
               public_call_binding as lint, return_origins as origins, size_measure as size)
from .replay import _check, _json, _write
from .structural import _public, _save, _sha

PROTOCOLS = {
    "java_access": "66cde16bdaf2b34ce12817edc70c42cd1d2c1cc65de375f2506dfa4b3ffe0f59",
    "return_origins": "5602260f1ddf9534a57e368a575f52548acfa34a22ce8c697ceb28621bc26440",
    "size_measure": "cc604048bb0dee15cf76ad207603a844c3323b9db8a0fd85b9e928bcd6cbf1e5",
    "call_binding": "e1a18861f2f7c35f8ca448d59cd55121c4d9b3b6472956491c28d3d963ef84c5",
    "public_call_binding": "01961efaf1dc68d8014c57b5c32c92af0af84ada8dd25e1c9e428a47a3cb181e",
    "call_binding_targets": "08d7736b89e19793e46a02b6d550789dcf7e02dbfa9046199073cea96556e50e",
}
ORDINARY = "5b894c7d18d064f8ec8c38731ac246bf0a4c2cf4f2fa75a25148a510a555c9b0"
PUBLIC = targets.PUBLIC


def manifest():
    hashes = {m.__name__.split(".")[-1]: _sha(Path(m.__file__).read_text(encoding="utf-8").encode())
              for m in (calls, targets, java, lint, origins, size)}
    _check(hashes == PROTOCOLS, "changed origins protocol")
    items, labels = size.freeze()
    _check(size.digest(items) == size.INPUTS and size.digest(labels) == size.LABELS, "changed size fixtures")
    access = java.inventory()
    _check(access["inputs"] == "2e114dbeb7702cfa94744befc8451a4cb43ef0d6f0fd0f41ca19b692a3c9ecdf"
           and access["labels"] == "bd80fe036cd279774a7dbf20166f5a8e3bf20429551c70510fb4a5d6611e533c",
           "changed declaration fixtures")
    inventory = origins.inventory()
    ordinary = calls.manifest()
    extra = targets.examples()
    _check(calls.digest(ordinary) == ORDINARY, "changed ordinary calls")
    panels = dict(java_access=access["cases"], return_origins=len(inventory["rows"]),
                  size_measure=len(items), call_binding=len(ordinary), call_binding_targets=len(extra))
    _check(panels == dict(java_access=215, return_origins=51, size_measure=400,
                          call_binding=86, call_binding_targets=51), "changed classroom denominators")
    size_counts = size.summary(items, labels)
    # JSON object names are strings even when the original Counter uses integers.
    size_counts["modelCounts"] = {str(n): count for n, count in size_counts["modelCounts"].items()}
    return dict(protocols=hashes, panels=panels, history=len(inventory["history"]),
                registration=dict(java_access=access, return_origins=origins.FROZEN,
                                  size_measure=size_counts, call_binding=ORDINARY,
                                  call_binding_targets=targets.FROZEN, public_call_binding=PUBLIC))


def _access(out):
    payload = _save(out, "java_access", java.run())
    tasks, labels = java.cases()
    result = java.score(tasks, labels, payload["answers"])
    _check(result == payload["score"] and payload["inventory"] == java.inventory(), "changed access replies")
    return result


def _return(out, times, baseline):
    # The independent origin reference predates other panels by one release.
    normal = origins.measure(baseline=baseline)
    reverse = origins.measure(reverse=True, baseline=baseline)
    times["returnsMs"], times["returnsReverseMs"] = normal.pop("timesMs"), reverse.pop("timesMs")
    _check(reverse.pop("reverse") and not normal.pop("reverse") and normal == reverse,
           "origin responses changed with traversal order")
    payload = _save(out, "return_origins", normal)
    _check(len(payload["history"]) == 8 and len(payload["rows"]) == 51, "lost origin responses")
    return {key: payload[key] for key in ("totals", "baselineFacts", "historyGrades",
                                         "equivalent", "unchanged", "rowsSha256")}


def _whole_array(queries):
    """Only declaration syntax, never a label or successful prediction, picks positions.

    Ask at *all* unprofiled matrix sites. Their subset with written
    dimensions will be selected by the independent evidence projector.
    """
    answers = []
    for q in queries:
        if q["models"] is not None or q["policy"] != "ordinary":
            continue
        name = q["file"]
        p = q["byteOffset"]
        view = Inspector({name: q["source"]})
        args = name, p["start"], p["end"]
        result = view.assess(*args, fact="size_measure", contract={"required": "whole-array"})
        answer = result["facts"]["size_measure"]
        plain = view.at(*args, facts="size_measure")["facts"]["size_measure"]
        _check("comparison" not in plain and plain == {k: v for k, v in answer.items() if k != "comparison"},
               "a size requirement changed the underlying fact")
        answers.append(dict(id=q["id"], fact=answer))
    return answers


def _sizes(out, times, baseline):
    queries, labels = size.freeze()
    answers, times["size"] = size.predict(queries, baseline)
    payload = _save(out, "size_measure", answers)
    scores = _save(out, "size_measure-score", size.score(labels, payload))
    if baseline:
        return dict(score=scores)
    access = Counter()
    for q, row in zip(queries, payload["rows"], strict=True):
        if q["policy"] != "ordinary":
            access["typedControl"] += 1
            continue
        p = q["byteOffset"]
        req = None if q["models"] is None else dict(models=q["models"])
        answer = _public("size_measure", q["file"], {q["file"]: q["source"]}, (p["start"], p["end"]), req)
        _check(answer == row["fact"], "size adapter drift")
        access["public"] += 1
    rows = _save(out, "whole-array", _whole_array(queries))
    return dict(score=scores, access=access, unprofiled=len(rows))


def _calls(out, fixtures, baseline):
    key = "arity" if baseline else "call_binding"
    ordinary = _save(out, key, calls.assess(key))
    results = {key: ordinary["outcomes"]}
    if not baseline:
        extra = _save(out, "call_binding_targets", targets.assess())
        results["targets"] = targets._summary(extra)
    folder, lock = fixtures / "official", fixtures / "protocols" / "index.json"
    manifest, sources = lint.catalog(folder)
    _check(manifest == json.loads(lock.read_bytes()) and lint.digest(manifest) == PUBLIC,
           "changed Pylint files or call locations")
    count = sum(len(f["sites"]) for f in manifest["files"])
    diagnostics = sum(len(f["diagnostics"]) for f in manifest["files"])
    _check((count, diagnostics) == (110, 27), "changed external denominators")
    score = _save(out, "public-" + key, lint.evaluate(manifest, sources, key))
    if not baseline:
        rows = _save(out, "public-targets", targets.full_public(folder, lock))
        _check(len(rows) == count, "incomplete diagnostic inputs")
        responses = {}
        for row in rows:
            responses.setdefault(row["path"] + ".py", []).append(row["answer"])
        _check(lint.evaluate(manifest, sources, key, query=lambda f, *_: responses[f]) == score,
               "inconsistent diagnostic projections")
    return results, dict(commit=lint.COMMIT, manifest=PUBLIC, sites=count, diagnostics=diagnostics,
                         counts=score["counts"])


def run(out, fixtures, *, reference=None):
    out, fixtures = Path(out), Path(fixtures)
    _check(not out.exists() or not any(out.iterdir()), "use a new output directory")
    out.mkdir(parents=True, exist_ok=True)
    engine = engine_digest()
    _check(reference is None or reference in ("0.18", "0.19")
           and engine == {"0.18": origins.BASELINE, "0.19": size.BASE}[reference],
           "reference must use the registered source tree")
    locks, times = manifest(), {}
    started = perf_counter_ns()
    panels = {}
    if reference != "0.19":
        panels["return_origins"] = _return(out, times, reference == "0.18")
    external = None
    if reference != "0.18":
        panels["java_access"] = _access(out)
        panels["size_measure"] = _sizes(out, times, reference == "0.19")
        panels["bindings"], external = _calls(out, fixtures, reference == "0.19")
    times["wallNs"] = perf_counter_ns()-started
    _check(manifest() == locks and engine == engine_digest(), "changed source or registration")
    summary = dict(schema=1, reference=reference, engineSha256=engine, lock=locks,
                   panels=panels, external=external,
                   evidence={p.name: _sha(p.read_bytes()) for p in sorted(out.iterdir())})
    _write(out, "measurements", times)
    _write(out, "summary", summary)
    return summary


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--fixtures", type=Path, required=True)
    cli.add_argument("--reference", choices=("0.18", "0.19"))
    args = cli.parse_args()
    report = run(args.out, args.fixtures, reference=args.reference)
    print(_json({k: v for k, v in report.items() if k not in {"evidence", "lock"}}).decode().strip())
