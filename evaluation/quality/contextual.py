"""Reproduce bounded, source-only context and contract exercises.

Derive all denominators before querying a candidate. Archived measurements
and first attempts are immutable. Separate time from semantic evidence.
"""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns

from jstring import Inspector
from jstring.arguments import check_range
from jstring.structure import enclosing
from evaluation.cwe.replay import engine_digest
from . import (arguments, condition_corpus as eslint, context_controls, context_oracle, iterations,
               precision_contract, promotions, representation, script_oracle, uses)
from .replay import _check, _json, _untimed, _write

ORACLES = {
    "promotions": "b89c8547b96b1a19d212fabc5e071bc52510d6a925fa7c9c2f3adf13c4365226",
    "arguments": "7af7e57e6ba8b35ee85cb21d466ff2dafbd6474e8c7e0c6b3bb2c1a591a8bd14",
    "uses": "1a5982ec87330d76b58dff4dc4b4383ba12e69cc7c64a97daa2d9cfa7999f487",
    "iterations": "8e01f7ab255cc2f45675528cc59c2ca69eee141b9209163d70c141441e291597",
    "representation": "dc852adc55121c6888c6284150ba06cdd18f872ae2efd0f75d5306c8902b6c10",
    "contexts": "e33a9d741bb19be936b32201c19d8d2155a5ae345ac15aedfd54616321af56ba",
    "controls": "2f58fbb690047c6b82655275f411015cb2f7a4a60229f060ff162adbc8ed105e",
    "scripts": "9bd668d208423b21691381cf4acf6cd317161376a85160775459df697351a9cd",
    "scriptLabels": "db8efd3f5be471c9ed0345419996f9407a30ec23f7cea75abf19207e00c92921",
    "coordinates": "97496c735de32d87c51a947ef1d34a48bd422c1641a83e27279e6e3ef8c8f2e5",
    "coordinateLabels": "169f6b0e84842bceec87a3356e4018703366c8161c9163ad6afa78db6bb8b3d0",
}
LOCK = {
    "context-initial": "2f1b287e26816cbbfef21be0ad49f8b110710b0a490f17985b4d1e76a2c49e2a",
    "script-v14": "b8dd89183603e77ffbd6d61b3fe9752c378a453a981ba55561f0b54bc1eb22f3",
    "script-blind": "ca82d518e39981c8d23ba123f1781a6e17b93b62f3af52244f3efa15d2f34b6b",
    "eslint-v14": "c732071883923105b8c623b64440df969486a88519efe929be52ba51872ab449",
    "eslint-initial": "5471f26d0b5790416585cc256fc0a628e402cc27d03893adb70fdfd60fed2ba3",
}
LICENSE = "3b6be04f862a077a4b97929dbf247299360824d9365f8603c263769303ace18c"


def _locked(key):
    raw = (Path(__file__).parent / "controls" / "contexts" / f"{key}.json").read_bytes()
    _check(sha256(raw).hexdigest() == LOCK[key], f"changed archive {key}")
    return json.loads(raw)


def _validate():
    queries, labels = script_oracle.fixtures()
    precision = precision_contract.lock()
    actual = dict(arguments=arguments.freeze()["inputsSha256"], uses=uses.freeze()["inputsSha256"],
                  promotions=promotions.freeze()["inputsSha256"],
                  iterations=iterations._digest(list(iterations.cases())),
                  representation=representation._digest(list(representation.cases())),
                  contexts=context_oracle.fingerprint(context_oracle.corpus()),
                  controls=context_oracle.fingerprint(context_controls.corpus()),
                  scripts=script_oracle._digest(queries), scriptLabels=script_oracle._digest(labels),
                  coordinates=precision["inputSha256"], coordinateLabels=precision["labelSha256"])
    _check(actual == ORACLES, "changed classroom exercise")
    for key in LOCK:
        _locked(key)


def _public(key, rows, times):
    """Validate each public selection, repeat query and proof shape."""
    cold = repeat = 0
    documents = []
    for row in rows:
        contract = key == "arguments" and row["interval"] is not None
        if key == "arguments":
            file, start, end = row["call"]
            source = row["source"]
        elif key == "promotions":
            file, source = row["file"], row["source"]
            start, end = row["position"]
        elif key == "uses":
            file, source, start, end = "Layout.java", row["source"], row["write"], row["write"] + 1
        else:
            file, source, start, end = row["query"]
        view = Inspector({file: source})
        if contract:
            node = view.evaluator.exact_node(file, start, end)
            document = arguments._document(row, view, node)
            query, args, kwargs = check_range, (view, file, node, document), {}
        else:
            query, args, kwargs = view.at, (file, start, end), dict(facts=key)
        t0 = perf_counter_ns()
        a = query(*args, **kwargs)
        t1 = perf_counter_ns()
        b = query(*args, **kwargs)
        t2 = perf_counter_ns()
        cold += t1 - t0
        repeat += t2 - t1
        _check(a == b, f"unstable {key} result")
        if contract:
            result = a
        else:
            _check(a["file"] == file and a["byteOffset"] == dict(start=start, end=end), f"changed {key} position")
            result = a["facts"][key]
        documents.append(result)
    times["public-" + key] = dict(firstNs=cold, repeatNs=repeat)
    return documents


def _verify(key, item, answer):
    if key == "arguments":
        return arguments._check(item, answer)
    if key == "promotions":
        return promotions._score(item, answer)
    if key == "uses":
        view = Inspector({"Layout.java": item["source"]})
        node = view.evaluator.exact_node("Layout.java", item["write"], item["write"] + 1)
        unit = view._unit(enclosing(node), "java")
        return (uses._check("Layout.java", item, answer, unit) or uses._interpret(item, answer))
    raise ValueError("unsupported fact")


def _public_projection(key, answer):
    if key == "iterations":
        _check(bool(answer.get("assumptions")) == (answer.get("proof") == "builtin-range"),
               "unexpected iteration assumptions")
        return {k: answer[k] for k in ("status", "bounded", "count") if k in answer}
    if key == "representation":
        if not answer["complete"]:
            _check(answer["kind"] == "unknown" and answer["reasons"], "unsupported literal revealed a result")
            return None
        return {k: v for k, v in answer.items() if k not in {"evidence", "reasons", "complete"}}
    raise ValueError("unsupported projection")


def _local(out, times, summary):
    for key, module in (("uses", uses), ("arguments", arguments), ("promotions", promotions)):
        for baseline in (True, False):
            name = key + ("-previous" if baseline else "")
            report = _untimed(module.run(baseline), times, name)
            _check(report["inputsSha256"] == ORACLES[key], f"{key} input changed")
            if not baseline:
                # Width profiles are deliberately not a default CLI option.
                rows = [case for case in module.fixtures() if case.get("model") is None]
                documents = _public(key, rows, times)
                outcomes = [_verify(key, row, answer) for row, answer in zip(rows, documents, strict=True)]
                if key == "promotions":
                    _check(len(rows) == 290 and not set(outcomes) - {"matched", "guarded"},
                           "unexpected portable promotion result")
                else:
                    _check(Counter(outcomes) == report["outcomes"], f"{key} public outcomes disagree")
                _write(out, key + "-public", dict(answers=documents, outcomes=outcomes))
            _write(out, name, report)
            summary[name] = report
    for key, module in (("iterations", iterations), ("representation", representation)):
        rows = list(module.cases())
        for mode in ("baseline", key):
            name = key + "-previous" if mode == "baseline" else key
            report = _untimed(module.run(mode, rows), times, name, ("coldNs", "warmNs", "budgetNs"))
            _check(report["oracleSha256"] == ORACLES[key], f"{key} oracle changed")
            if mode == key:
                documents = _public(key, rows, times)
                for answer, direct in zip(documents, report["answers"], strict=True):
                    expected = direct["fact"] if key == "iterations" else direct
                    _check(_json(_public_projection(key, answer)) == _json(expected),
                           f"public {key} disagrees with direct answer")
                _write(out, key + "-public",
                       [dict(file=row["query"][0], start=row["query"][2], end=row["query"][3], answer=answer)
                        for row, answer in zip(rows, documents, strict=True)])
            _write(out, name, report)
            summary[name] = {k: v for k, v in report.items() if k != "answers"}


def _coordinates(out, times):
    rows = list(precision_contract.cases())
    timing = {}
    answers = _public("representation", [dict(query=q) for q, _ in rows], timing)
    times["coordinates"] = timing["public-representation"]
    counts = Counter()
    documents = []
    for (query, expected), answer in zip(rows, answers, strict=True):
        projected = _public_projection("representation", answer)
        if projected is None:
            outcome = "unknown"
        elif (projected.get("kind") == "decimal" and projected.get("format") == expected["format"]
              and projected.get("exact") is expected["exact"]):
            outcome = "correct"
        else:
            outcome = "wrong"
        counts[outcome] += 1
        counts["exact" if expected["exact"] else "wouldRound"] += 1
        documents.append(dict(file=query[0], start=query[2], end=query[3], expected=expected,
                              prediction=projected, outcome=outcome))
    _write(out, "coordinates", documents)
    return counts


def _contexts(out, times, summary):
    for fact in ("state", "contexts"):
        name = "contexts-previous" if fact == "state" else "contexts"
        data = _untimed(context_oracle.evaluate(fact), times, name, ("first", "repeat"))
        _check(data["sha256"] == ORACLES["contexts"], "context corpus changed")
        _write(out, name, data)
        summary[name] = data["total"]
    cases = context_controls.corpus()
    context_controls.inventory(cases)
    before = context_controls.audit(cases, _locked("context-initial"))
    current = _untimed(context_controls.evaluate("contexts", cases), times, "controls", ("first", "repeat"))
    observations = dict(primary=current, updates=context_controls._updates(cases))
    after = context_controls.audit(cases, json.loads(_json(observations)))
    _check(_json(before["labelMismatches"]) == _json(after["labelMismatches"]), "quarantine changed")
    _write(out, "control-scores", observations)
    _write(out, "control-audit", dict(initial=before, replay=after))
    summary["controls"] = after


def _scripts(out, times, summary):
    queries, labels = script_oracle.fixtures()
    current = _untimed(script_oracle.predict(queries), times, "scripts")
    reports = {}
    for key in ("script-v14", "script-blind", "scripts"):
        pred = current if key == "scripts" else _locked(key)
        data = script_oracle.score(queries, labels, pred)
        reports[key] = data
        summary[key] = {k: v["total"] for k, v in data["scores"].items()}
    _write(out, "script-predictions", current)
    _write(out, "script-audit", reports)
    delta = Counter()
    for truth, first, last in zip(labels, reports["script-blind"]["outcomes"],
                                  reports["scripts"]["outcomes"], strict=True):
        if first != last:
            delta[f"{truth['panel']} {first} -> {last}"] += 1
    summary["blindToCurrent"] = delta


def _conditions(folder, out, times):
    raw = (folder / "no-constant-condition.js").read_bytes()
    _check(sha256(raw).hexdigest() == eslint.FIXTURE_HASH
           and sha256((folder / "LICENSE").read_bytes()).hexdigest() == LICENSE,
           "changed ESLint classroom suite or license")
    manifest, sources = eslint.inventory(raw)
    _check(sha256(eslint.serialize(manifest).encode()).hexdigest() == eslint.INVENTORY_HASH,
           "changed ESLint inventory")
    start = perf_counter_ns()
    report = eslint.evaluate(manifest, sources, Inspector)
    times["eslint"] = dict(elapsedNs=perf_counter_ns() - start)
    _write(out, "eslint", report)
    old = _locked("eslint-v14")
    initial = _locked("eslint-initial")
    fields = ("group", "index", "label", "mode", "kind", "span")
    stats = {}
    for key, result in report["results"].items():
        changes = Counter()
        for a, b, c in zip(old["results"][key]["rows"], initial["results"][key]["rows"],
                           result["rows"], strict=True):
            _check(all(a[k] == b[k] == c[k] for k in fields), "changed ESLint label or position")
            if b["status"] != c["status"]:
                changes[f"{c['mode']} {c['kind']} {c['label']} {b['status']} -> {c['status']}"] += 1
        stats[key] = dict(v14=old["results"][key]["counts"], initial=initial["results"][key]["counts"],
                          replay=result["counts"], initialToReplay=changes)
    return dict(input=eslint.FIXTURE_HASH, inventory=eslint.INVENTORY_HASH, license=LICENSE, facts=stats)


def run(out, *, conditions=None):
    if out.exists() and any(out.iterdir()):
        raise ValueError("an empty output directory is required")
    out.mkdir(parents=True, exist_ok=True)
    digest = engine_digest()
    _validate()
    times, results = {}, {}
    _local(out, times, results)
    results["coordinates"] = _coordinates(out, times)
    _contexts(out, times, results)
    _scripts(out, times, results)
    report = dict(schema=1, engineSha256=digest, inputs=ORACLES, controls=LOCK, classroom=results)
    if conditions:
        report["eslint"] = _conditions(conditions, out, times)
    _check(engine_digest() == digest, "engine changed during replay")
    report["evidence"] = {p.name: sha256(p.read_bytes()).hexdigest()
                          for p in sorted(out.iterdir()) if p.is_file()}
    _write(out, "measurements", times)
    _write(out, "summary", report)
    return report


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--conditions", type=Path, help="directory with the locked ESLint test and LICENSE")
    args = cli.parse_args()
    try:
        report = run(args.out, conditions=args.conditions)
    except (KeyError, OSError, ValueError) as exc:
        cli.error(str(exc))
    print(json.dumps(dict(engineSha256=report["engineSha256"], evidenceFiles=len(report["evidence"]),
                          summarySha256=sha256(_json(report)).hexdigest()), sort_keys=True))


if __name__ == "__main__":
    main()
