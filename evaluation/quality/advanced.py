"""Replay the extended classroom facts, with an optional independent syntax run.

The previous protocol is retained in replay.py. In this protocol scores and
evidence never depend on clock values. No exercise is imported or executed.
"""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from time import perf_counter_ns

from jstring import Inspector
from evaluation.cwe.replay import engine_digest
from . import (architecture, arity, binding_trial, caller_oracle, guard_oracle, lexical_corpus,
               loop_progress, observations, operator_trial, primitive_oracle, py_bindings, quotients, shift_counts,
               sql_logic)
from .replay import _check, _json, _untimed, _write

CONTROLS = Path(__file__).parent / "controls"
ORACLES = {
    **observations.INPUTS,
    "sql_logic": "90424d22e38ceb147edfd3d3858af9a65ef1508ec9072bf9c0b839c8bd74d652",
    "callers": "40f5a5edc015ae9b745d36db9475e73235a9c0d795acf0331c0f34456f55a562",
    "architecture": "341ffe803d49e33290a0aa8b9c8752f1a33154145caf3bfee1fabe81b826df0d",
    "binding": "d52aadb0b5cc67d9d81f4117cfdbf09e574f0c7c3cb75abab43bb644b39987c4",
    "primitives": "c882a2ec69ad915f0ee94b1acaf28723957872c0921879db392cdc504cdfe94b",
}
_LOCK = {
    "primitive-v1": "02b3e2e0ede2a7c006bb6a1fdec0ec39ee545566fd3eb49441d4d949c1d88011",
    "independent-boundaries": "d56d6350708e1749aad1e3ce69e989ee0e2548f033197cbaf90cdf02be531675",
    "independent-observations": "4e5179d288d8f51e777329116c6017d3413d909618aecbae61e80521707e8a71",
}


def _locked(key):
    data = (CONTROLS / f"{key}.json").read_bytes()
    _check(sha256(data).hexdigest() == _LOCK[key], f"changed control {key}")
    return json.loads(data)


def _boundary():
    old = _locked("independent-observations")
    current, counts = [], Counter()
    for (ext, label, source, expected), before in zip(_locked("independent-boundaries"), old, strict=True):
        _check((before["extension"], before["label"], before["expected"]) == (ext, label, expected),
               "changed boundary definition")
        a, expression, b = source.split("§")
        start = len(a.encode())
        span = start, start + len(expression.encode())
        file = "Panel." + ext
        answer = Inspector({file: a + expression + b}).at(file, *span, facts="guards")
        prediction, _ = guard_oracle.project("guards", answer, a + expression + b, span)
        reference = before["response"]
        _check(reference["byteOffset"] == dict(start=span[0], end=span[1]), "changed boundary position")
        for name, value in [("initial", reference["verdict"]), ("current", prediction)]:
            if expected == "unknown":
                outcome = "abstained" if value == "unknown" else "unsupported"
            else:
                outcome = guard_oracle.grade(expected, value)
            counts[name + "-" + outcome] += 1
        current.append([ext, label, span, expected, reference["verdict"], prediction])
    return dict(inputs=_LOCK["independent-boundaries"], first=_LOCK["independent-observations"],
                counts=counts, rows=current)


def _project(key, item):
    if key == "quotients":
        if not item["complete"] and item["zeroDivisor"] == item["quotientOverflow"] == "unknown":
            return None
        return {k: v for k, v in item.items() if k not in {"reasons", "evidence"}}
    if not item["complete"]:
        return None
    if key == "shifts":
        return {k: item[k] for k in shift_counts._FIELDS if k in item}
    values = {k: v for k, v in item.items() if k not in {"complete", "reasons", "evidence"}}
    if key == "arity":
        target, = (site for site in item["evidence"] if site["role"] == "declaration")
        values["declarationOffset"] = target["byteOffset"]["start"]
    return values


def _public(key, rows, answers):
    """Catches a broken public adapter even when a direct unit test still passes."""
    first = repeat = 0
    counts = Counter()
    for row, expected in zip(rows, answers, strict=True):
        if key == "sql_logic":
            file = "math.sql"
            source, start, end = row["query"]
        else:
            file, source, start, end = row["query"]
        t0 = perf_counter_ns()
        view = Inspector({file: source})
        a = view.at(file, start, end, facts=key)
        t1 = perf_counter_ns()
        b = view.at(file, start, end, facts=key)
        t2 = perf_counter_ns()
        _check(a == b, f"{key} unstable public answer")
        item = a["facts"][key]
        if expected == "grammar":
            _check(not item["complete"] and view.evaluator.source_error(file) == "sql parse error",
                   "unexpected syntax support")
            counts["grammar"] += 1
            continue
        _check(a["byteOffset"] == dict(start=start, end=end)
               and _json(_project(key, item)) == _json(expected), f"{key} public query disagrees")
        counts["verified"] += 1
        first += t1 - t0
        repeat += t2 - t1
    return counts, dict(firstNs=first, repeatNs=repeat)


def _quantities(out, times, summary):
    for key, module in [("shifts", shift_counts), ("quotients", quotients),
                        ("arity", arity), ("sql_logic", sql_logic)]:
        rows = list(module.cases())
        _check(module._digest(rows) == ORACLES[key], f"{key} input changed")
        answer = module.run("logic" if key == "sql_logic" else key, rows)
        report = _untimed(answer, times, key)
        checked, times[key + ":public"] = _public(key, rows, report["answers"])
        report["public"] = checked
        _write(out, key, report)
        summary[key] = {k: v for k, v in report.items() if k != "answers"}


def _synthetic(out, times):
    summary = {}
    _quantities(out, times, summary)
    for name, trial in [("architecture", architecture.run), ("loops", lambda: loop_progress.run(False))]:
        result = _untimed(trial(), times, name)
        _check(result["inputsSha256"] == ORACLES[name] and not result["failures"],
               f"{name} inputs or results changed")
        _write(out, name, result)
        summary[name] = result
    for name in ("direct", "callers"):
        result = _untimed(caller_oracle.evaluate(name, details=True), times, name, ("first", "repeat"))
        _check(result["sha256"] == ORACLES["callers"], "caller inputs changed")
        _write(out, name, result)
        summary[name] = dict(counts=result["overall"], diagnostics=result["diagnostics"])
    for name in ("state", "constraints", "reachability", "relations", "guards"):
        result = _untimed(guard_oracle.evaluate(name), times, name, ("first", "repeat"))
        _check(result["sha256"] == ORACLES["guards"], "guard inputs changed")
        _write(out, "guard-" + name, result)
        summary["guard-" + name] = dict(totals=result["totals"], byTruth=result["byTruth"])
    primitives = _untimed(primitive_oracle.evaluate(), times, "primitives", ("first", "repeat"))
    initial = _locked("primitive-v1")
    _check(primitives["sha256"] == ORACLES["primitives"], "primitive inputs changed")
    changes = primitive_oracle.compare(initial, primitives)
    _write(out, "primitives", dict(primitives, comparison=changes))
    summary["primitives"] = dict(initial=initial["totals"], counts=primitives["totals"], delta=changes["delta"])
    boundaries = _boundary()
    _write(out, "boundaries", boundaries)
    summary["boundaries"] = boundaries["counts"]
    lexical = _untimed(py_bindings.evaluate(), times, "binding", ("firstMs", "repeatMs"))
    _check(lexical["sha256"] == ORACLES["binding"], "binding inputs changed")
    _write(out, "binding", lexical)
    summary["binding"] = {k: v for k, v in lexical.items() if k != "queries"}
    return summary


def run(out, *, fixtures=None, ruff=None, scanner=None):
    if out.exists() and any(out.iterdir()):
        raise ValueError("an empty output directory is required")
    out.mkdir(parents=True, exist_ok=True)
    initial, times = engine_digest(), {}
    summary = dict(schema=1, engineSha256=initial, inputs=ORACLES, controls=_LOCK,
                   classroom=_synthetic(out, times))
    if fixtures:
        report = binding_trial.run(fixtures / "unbound")
        _write(out, "pylint", report)
        summary["pylint"] = {k: v for k, v in report.items() if k != "rows"}
    if ruff:
        result = lexical_corpus.evaluate(*lexical_corpus.load_fixture(ruff))
        for name, data in result["reports"].items():
            result["reports"][name] = _untimed(data, times, "ruff-" + name, ("firstMs", "repeatMs"))
        _write(out, "ruff", result)
        summary["ruff"] = dict(input=result["manifest"]["sha256"],
                               decisions={k: v["outcomes"] for k, v in result["reports"].items()})
    if scanner:
        data, times["syntax"] = observations.measure(scanner, out / "syntax")
        summary["syntax"] = {k: data[k] for k in ("packSha256", "decisionsSha256", "totals")}
        if data["decisionsSha256"] == operator_trial.LEDGER:
            paired, times["operator"] = operator_trial.run(out / "syntax")
            _write(out, "operator", paired)
            summary["operator"] = {k: v for k, v in paired.items() if k != "rows"}
        else:
            summary["operator"] = dict(comparable=False, reason="different reference ledger")
    _check(initial == engine_digest(), "engine changed during replay")
    summary["evidence"] = {p.relative_to(out).as_posix(): sha256(p.read_bytes()).hexdigest()
                           for p in sorted(out.rglob("*")) if p.is_file()}
    _write(out, "measurements", times)
    _write(out, "summary", summary)
    return summary


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", required=True, type=Path)
    cli.add_argument("--fixtures", type=Path, help="verified directory with unbound/")
    cli.add_argument("--ruff", type=Path, help="verified F823 directory with license")
    cli.add_argument("--ast-grep", help="optional scanner for the five syntax trials")
    args = cli.parse_args()
    try:
        report = run(args.out, fixtures=args.fixtures, ruff=args.ruff, scanner=args.ast_grep)
    except (OSError, KeyError, ValueError, subprocess.SubprocessError) as exc:
        cli.error(str(exc))
    print(json.dumps(dict(engineSha256=report["engineSha256"], evidenceFiles=len(report["evidence"]),
                          summarySha256=sha256(_json(report)).hexdigest()), sort_keys=True))


if __name__ == "__main__":
    main()
