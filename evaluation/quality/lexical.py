"""Closed, position-preserving trials for local storage and interpretation.

Reading from a file is optional except for the independently licensed lint
fixtures. Only inspect their text. No imports, builds or language runtimes are
required for analyzed inputs. The CPU/clock measurements are separate.
"""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns

from jstring import Inspector
from jstring.structure import enclosing
from jstring.units_of_text import describe as describe_units
from evaluation.cwe.replay import engine_digest
from . import (extension_oracle, extra_conditions, go_integers, lexical_history as history,
               normal_paths, paired_lint, path_trials, truth_oracle, units_of_text as units)
from .replay import _check, _json, _write

CONTROL = Path(__file__).resolve().parent / "controls" / "lexical"
HISTORY = "64102babc6901657dfeaa5a946ccc5c09d2000e6d6b64baddf876b6a0f948b3a"
TEXT = "13f4015a1b58f9e535fc1f97b323e83193f9a89ce5e5dbdce23a71ed81f18115"
LOCK = dict(history=HISTORY, text=TEXT, go=go_integers.CORPUS_HASH,
            extensions=extension_oracle.FROZEN, typescript=extra_conditions.INPUTS,
            typescriptLabels=extra_conditions.LABELS, panels=paired_lint.LOCKS,
            baselines=paired_lint.BASELINES)
_GO = ("shifts", "shift_operands")


def _archive():
    return history.read_history(CONTROL / "attempts16.json", HISTORY)


def _store(out, key, packet):
    data = truth_oracle.encode(packet)
    (out / (key+".json")).write_bytes(data)
    return json.loads(data)


def _truth(out, name, original):
    module = history.PANELS[name]
    if module is normal_paths:
        _check(original["manifestSha256"] == module.FROZEN, "changed path inventory")
        packet = _store(out, name, module.capture(Inspector))
        report = module.score(packet)
    else:
        inputs, labels = module.corpus()
        _check(truth_oracle._digest(inputs) == original["manifestSha256"] == module.INPUTS
               and truth_oracle._digest(labels) == module.LABELS, "different truth panel")
        result = module.predict(inputs) if module is truth_oracle else module.predict(inputs, Inspector)
        packet = _store(out, name, result)
        report = module.score(inputs, labels, packet)
    keys, statuses = history.order(report)
    _check(keys == original["orderSha256"], "altered or missing query identity")
    _store(out, name+"-score", report)
    first = original["runs"][original["first"]]["statuses"]
    prior = original["runs"]["v12"]["statuses"]
    # Keep attempted answers, including incorrect constant claims at positions
    # with no normal completion. Only the candidate has to pass these checks.
    allowed = ({"exact", "normal", "abstained", "unknown", "narrowed"} if module is normal_paths
               else {"unconditional", "conditional", "unresolved", "protected"})
    _check(set(statuses) <= allowed, f"unexpected or incorrect {name} observation")
    lost = [i for i, (a, b) in enumerate(zip(prior, statuses, strict=True))
            if a != b and a not in {"unresolved", "unknown", "narrowed"}]
    return dict(positions=len(statuses), outcomes=Counter(statuses), groups=report["groups"],
                first=original["first"], initialDelta=history.transition(first, statuses),
                priorDelta=history.transition(prior, statuses), lost=lost)


def _go(out):
    m = go_integers
    cases = m.corpus()
    _check(sha256(m.inventory(cases).encode()).hexdigest() == LOCK["go"], "changed Go questions")
    rows, counts, pairs = [], {key: Counter() for key in _GO}, Counter()
    for i, case in enumerate(cases):
        view = Inspector(case.files)
        results, grades = {}, {}
        for key in (_GO if i%2 == 0 else _GO[::-1]):
            answer = view.at(m.FILE, *case.span, facts=key)
            _check(answer["byteOffset"] == dict(start=case.span[0], end=case.span[1]), "bad Go position")
            fact = results[key] = answer["facts"][key]
            grade = grades[key] = m.grade(case, fact)
            _check(grade in {"exact", "abstained", "unknown"}, "incorrect Go answer")
            counts[key][grade] += 1
        for key in _GO:
            _check(results[key] == view.at(m.FILE, *case.span, facts=key)["facts"][key], "Go cache drift")
        pairs["/".join(grades[k] for k in _GO)] += 1
        rows.append(dict(index=i, family=case.family, span=case.span, grades=grades, results=results))
    _store(out, "go-shifts", rows)
    return dict(total=len(rows), counts=counts, pairs=pairs)


def _measure(view, case):
    file, span = case["file"], case["selected"]
    if case["group"] == "invalid":
        # Six deliberately malformed / foreign Node requirements cannot be
        # represented by the high-level byte and unit interface.
        view.at(file, *span, facts="text_units")
        ev = view.evaluator
        node = ev.exact_node(file, *span)
        unit = view._unit(enclosing(node), ev.language_of(file))
        return describe_units(view._dataflow, file, node, unit,
                              requirement=units._document(case, node, view))
    if case["document"]:
        row = view.measure_text(file, *span, required_unit=case["document"])
    else:
        row = view.at(file, *span, facts="text_units")
    _check(row["byteOffset"] == dict(start=span[0], end=span[1]), "bad text anchor")
    return row["facts"]["text_units"]


def _units(out):
    protocol = units.freeze()
    _check(protocol["inputsSha256"] == TEXT, "changed text inventory")
    rows = []
    for index, case in enumerate(units.fixtures()):
        view = Inspector({case["file"]: case["source"]})
        response = _measure(view, case)
        _check(response == _measure(view, case), "unstable text answers")
        status = units._score(case, response)
        _check(status in {"matched", "guarded", "unresolved"}, "incorrect measurement")
        rows.append(dict(index=index, group=case["group"], outcome=status, response=response))
    _store(out, "units", rows)
    return dict(protocol=protocol, outcomes=Counter(x["outcome"] for x in rows))


def _extensions(out):
    packet = _store(out, "extensions", extension_oracle.capture(Inspector))
    report = extension_oracle.score(packet)
    _check(set(report["totals"]) <= {"exact", "unknown", "abstained"}, "incorrect widening result")
    _store(out, "extensions-score", report)
    return {key: value for key, value in report.items() if key != "records"}


def _lint(out, folder, name):
    p = paired_lint
    manifest, sources = p.panel(name, folder/"fixtures"/name)
    _check(sha256(p.encode(manifest)).hexdigest() == p.LOCKS[name], "unexpected lint fixture")
    old = (CONTROL.parent/"contexts"/"eslint-v14.json" if name == "eslint" else
           CONTROL/(name+".advbase.predictions.json"))
    frozen = p._read(old, p.BASELINES[name])
    packet = _store(out, "lint-"+name, p.predict(manifest, sources, Inspector))
    report = p.score(manifest, frozen, packet)
    _store(out, "lint-"+name+"-scores", report)
    _check(not any(report["controlChanges"].values()), "answers changed after comment masking")
    for result in report["results"].values():
        _check(not any(row["current"]["status"] in p.FAILURES for row in result["rows"]),
               "invalid lint result")
    return dict(positions=len(manifest["sites"]), changes=report["controlChanges"],
                counts=report["results"]["original"]["counts"])


def _typescript(out, folder):
    t = extra_conditions
    t._checked(folder/"LICENSE", t.LICENSE)
    inputs, labels = t.inventory(t._checked(folder/t.FIXTURE, t.SOURCE))
    report = t.summary(inputs, labels)
    _check((report["inputs"], report["labels"]) == (t.INPUTS, t.LABELS), "changed TS fixture")
    packet = _store(out, "typescript", t._query(inputs, Inspector))
    scored = t.score(inputs, labels, packet)
    _store(out, "typescript-score", scored)
    return {k: v for k, v in scored.items() if k != "cases"}


def run(out, *, fixtures=None):
    out = Path(out)
    _check(not out.exists() or not any(out.iterdir()), "use a new output directory")
    out.mkdir(parents=True, exist_ok=True)
    digest = engine_digest()
    attempts = _archive()
    summary = dict(schema=1, engineSha256=digest, lock=LOCK, truth={})
    timings = {}

    def timed(key, func, *args):
        t = perf_counter_ns()
        result = func(out, *args)
        timings[key] = perf_counter_ns() - t
        return result

    for name in history.PANELS:
        summary["truth"][name] = timed(name, _truth, name, attempts[name])
    summary["uses"], timings["useQueries"] = timed("uses", path_trials.run)
    summary["go"] = timed("go", _go)
    summary["units"] = timed("units", _units)
    summary["extensions"] = timed("extensions", _extensions)
    if fixtures:
        summary["lint"] = {n: timed("lint-"+n, _lint, fixtures, n) for n in paired_lint.LOCKS}
        summary["typescript"] = timed("typescript", _typescript, fixtures/"ts")
    _check(engine_digest() == digest, "analyzer changed during replay")
    summary["evidence"] = {p.name: sha256(p.read_bytes()).hexdigest()
                           for p in sorted(out.iterdir()) if p.is_file()}
    _write(out, "measurements", timings)
    _write(out, "summary", summary)
    _check(all(not r["lost"] for r in summary["truth"].values()), "lost protected truth observations")
    _check(all(not r["delta"]["losses"] and not r["delta"]["failures"] for r in summary["uses"].values()),
           "invalidated use classifications")
    return summary


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fixtures", type=Path, help="locked lint fixtures plus the TS test")
    cli.add_argument("--out", required=True, type=Path)
    args = cli.parse_args()
    try:
        report = run(args.out, fixtures=args.fixtures)
    except (KeyError, OSError, ValueError) as exc:
        cli.error(str(exc))
    print(json.dumps(dict(engineSha256=report["engineSha256"], evidenceFiles=len(report["evidence"]),
                          summarySha256=sha256(_json(report)).hexdigest()), sort_keys=True))


if __name__ == "__main__":
    main()
