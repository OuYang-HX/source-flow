"""Offline, source-only replay with stable evidence separated from machine timings.

Pass a new output directory. No sample is imported, compiled or executed.
The optional externally maintained fixtures are verified by their adapters.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess

from evaluation.cwe.replay import engine_digest
from . import (anchors, dependency_graph, eager_reads, ecma_corpus, identity_paths, initialization, local_identity,
               numeric_conversions, order_relations, python_corpus, read_paths, slice_oracle,
               slice_trial, store_obligations, unbound_corpus)


def _json(value):
    return (json.dumps(value, sort_keys=True, ensure_ascii=False, indent=2) + "\n").encode()


def _check(test, message):
    if not test:
        raise ValueError(message)


def _write(directory, key, result):
    (directory / f"{key}.json").write_bytes(_json(result))


def _untimed(result, times, key, fields=("coldMs", "warmMs", "repeatMs", "coldNs", "warmNs")):
    times[key] = {k: result[k] for k in fields if k in result}
    return {k: v for k, v in result.items() if k not in fields}


def _synthetic(out, times):
    summary = {}
    eager = _untimed(eager_reads.run(), times, "operands")
    _check(eager["fixtureSha256"] == eager_reads._FIXTURE_SHA256 and not eager["failures"]
           and eager["counts"] == {"exact": 90, "guarded": 30}, "eager operand disagreements")
    summary["operands"] = eager
    for key, module in (("initialization", initialization), ("reads", read_paths)):
        data = _untimed(module.run(), times, key)
        _check(not data["differences"], f"{key} mismatches")
        summary[key] = data
    graphs = {}
    for lang in dependency_graph.EXTENSIONS:
        r = dependency_graph.evaluate(lang, baseline=False)
        _check(r["counts"]["exactGraphs"] == 64 and not r["counts"]["differentRepeats"],
               f"{lang} graph disagreement")
        graphs[lang] = _untimed(r, times, "dependencies-" + lang)
    summary["dependencies"] = graphs
    for mode in ("aliases", "identities"):
        tables = {}
        for name in identity_paths.FILES:
            r = identity_paths.run(name, mode)
            _check(not r["changed"] and not r["falseDefinites"], "incorrect identity proof")
            tables[name] = _untimed(r, times, mode + "-" + name)
        summary[mode] = tables
    for mode in ("reaching", "slice"):
        data = _untimed(slice_oracle.evaluate(mode, details=True), times, mode, ("first", "repeat"))
        _write(out, mode, data)
        _check(not data["diagnostics"], f"{mode} incomplete or erroneous")
        summary[mode] = {k: data[k] for k in ("sha256", "programs", "overall", "byExtension")}
        if mode == "slice":
            scores = data["overall"]["roots"]
            _check(scores["total"] == scores["exact"], "inexact dependency closure")
    for mode in ("baseline", "relations"):
        key = "order-" + mode
        r = _untimed(order_relations.run(mode), times, key)
        _write(out, key, r)
        _check(not r["scores"]["all"].get("incorrect"), "unsupported order claim")
        summary[key] = {k: v for k, v in r.items() if k != "answers"}
    rows = list(numeric_conversions.cases())
    for mode in ("baseline", "conversions"):
        key = "numbers-" + mode
        r = _untimed(numeric_conversions.run(mode, rows), times, key)
        _write(out, key, r)
        if mode == "conversions":
            for group in r["scores"].values():
                grid = group.get("grid", {})
                _check(grid.get("correctFact", 0) == grid.get("queries", 0)
                       and not group.get("control", {}).get("answered"), "conversion disagreements")
        summary[key] = {k: v for k, v in r.items() if k != "answers"}
    return summary


def _external(out, folder):
    summary = {}
    py, js = python_corpus, ecma_corpus
    root = folder / "python"
    result = py.evaluate(py.read_verified(root, py.SOURCE), py.read_verified(root, py.EXPECTED))
    _write(out, "python", dict(revision=py.REVISION, sha256=py.HASHES, **result))
    _check(not any(row["error"] for row in result["counts"].values()), "Python query error")
    summary["python"] = result["counts"]
    _, cases = js.verified((folder / "ecma" / "no-unreachable.js").read_bytes())
    result = js.evaluate(cases)
    _write(out, "ecma", dict(revision=js.REVISION, sha256=js.FIXTURE_HASH, inventorySha256=js.INVENTORY_HASH,
                            querySha256=js.QUERY_HASH, **result))
    _check(not result["counts"]["statements"]["error"], "JavaScript query error")
    summary["ecma"] = result["counts"]
    ub = unbound_corpus
    sources, inventory = ub.verified(folder / "unbound")
    for mode in ("reaching", "initialization"):
        result = ub.evaluate(sources, inventory["sites"], mode)
        name = "unbound-" + mode
        _write(out, name, dict(revision=ub.REVISION, inputSha256=ub.INPUT_HASH,
                               inventorySha256=ub.INVENTORY_HASH, **result))
        _check(not any(row["error"] for row in result["counts"].values()), "unbound query error")
        summary[name] = result["counts"]
    result = local_identity.evaluate(folder / "pointer")
    _write(out, "pointer", result)
    summary["pointer"] = {k: result[k] for k in ("counts", "conflicts", "inapplicable")}
    _check(not result["conflicts"] and all(r["combined"] in {"unknown", r["expected"]} for r in result["rows"]),
           "unexpected PointerBench prediction")
    return summary


def run(out: Path, *, fixtures=None, juliet=None, scanner=None):
    if out.exists() and any(out.iterdir()):
        raise ValueError("use a new or empty output directory")
    out.mkdir(parents=True, exist_ok=True)
    before = engine_digest()
    times = {}
    summary = {"schema": 1, "engineSha256": before, "generated": _synthetic(out, times)}
    if fixtures:
        summary["external"] = _external(out, fixtures)
    if scanner:
        initial, times["anchors"] = anchors.run(scanner, out)
        _write(out, "anchors", initial)
        expanded = slice_trial.run(scanner, initial)
        _write(out, "expanded", expanded)
        summary["selectors"] = {f: g["allRows"] for f, g in initial["results"].items()}
        summary["expansion"] = expanded["delta"]
        for table in [*summary["selectors"].values(), expanded["slice"]["allRows"]]:
            _check(not any(r.get("addedMiss") or r.get("boundaryRemoved") for r in table.values()),
                   "original positive or unknown control removed")
        if juliet:
            experiment = store_obligations.run(juliet, scanner)
            _write(out, "write-trial", experiment)
            # This previously failed policy is diagnostic. Keep its losses visible.
            summary["rejectedPolicy"] = experiment["delta"]
    elif juliet:
        raise ValueError("Juliet requires ast-grep")
    _check(engine_digest() == before, "engine changed during replay")
    summary["evidence"] = {p.name: sha256(p.read_bytes()).hexdigest()
                           for p in sorted(out.iterdir()) if p.is_file()}
    _write(out, "measurements", times)
    _write(out, "summary", summary)
    return summary


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--fixtures", type=Path, help="parent of python, ecma, unbound and pointer directories")
    cli.add_argument("--juliet", type=Path, help="verified SARD #111 archive for the write experiment")
    cli.add_argument("--ast-grep", help="enable syntax trials with ast-grep 0.51.4")
    args = cli.parse_args()
    try:
        summary = run(args.out, fixtures=args.fixtures, juliet=args.juliet, scanner=args.ast_grep)
    except (OSError, KeyError, ValueError, subprocess.SubprocessError) as exc:
        cli.error(str(exc))
    print(json.dumps(dict(engineSha256=summary["engineSha256"],
                          evidenceFiles=len(summary["evidence"]),
                          summarySha256=sha256(_json(summary)).hexdigest()), sort_keys=True))


if __name__ == "__main__":
    main()
