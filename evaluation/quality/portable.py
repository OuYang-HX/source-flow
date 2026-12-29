"""Replay the frozen C, C++ and Java exercises and check exact API responses."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
from time import perf_counter_ns

from jstring import Inspector
from evaluation.cwe.replay import engine_digest
from . import argument_origins, c_argument_origins, portable_extensions, portable_text
from .replay import _check, _json, _write
from .structural import _public, _save, _sha

CONTROL = Path(__file__).resolve().parent / "controls" / "portable"
PROTOCOL = "f2591a3daa1d3782c4fbe0b88f92d7fafb98f45cae5ca3f78dd891c8bf73e258"
ORIGINAL = "53ab0747af109ad71fbc2b2b1083138d207a8617cbed9a612f51ed3ffa138e8a"
_MODULES = {m.__name__.split(".")[-1]: m for m in
            (argument_origins, c_argument_origins, portable_extensions, portable_text)}


def manifest():
    data = (CONTROL / "portable18-lock.json").read_bytes()
    history = (CONTROL / "baseline18.json").read_bytes()
    _check(_sha(data) == PROTOCOL and _sha(history) == ORIGINAL, "changed portable controls")
    locks, first = json.loads(data), json.loads(history)
    _check(locks.keys() == _MODULES.keys() == first["first"].keys(), "unmatched portable exercises")
    return locks, first


def selected(key, lock):
    module = _MODULES[key]
    _check(_sha(Path(module.__file__).read_text(encoding="utf-8").encode()) == lock["protocol"],
           "changed scorer for " + key)
    if module is portable_text:
        inputs, labels = module.freeze()
        _check(module.digest(inputs) == lock["inputs"] and module.digest(labels) == lock["labels"]
               and len(inputs) == len(labels) == lock["sites"], "changed text selections")
        return inputs, labels
    rows = list(module.cases())
    _check(len(rows) == lock["sites"] and _sha(_json(rows)) == lock["lock"], "changed cases for " + key)
    return rows


def _clean(data):
    data.pop("timing", None)
    data.pop("elapsedMs", None)
    return data


def original(folder):
    """Run in the preceding checkout with only the evaluation files copied in."""
    out = Path(folder)
    _check(not out.exists() or not any(out.iterdir()), "use an empty output directory")
    out.mkdir(parents=True, exist_ok=True)
    locks, old = manifest()
    _check(engine_digest() == old["engine"], "wrong original engine")
    for key, lock in locks.items():
        module = _MODULES[key]
        frozen = selected(key, lock)
        if module is portable_extensions:
            data = module.run("baseline", frozen)
        elif module is portable_text:
            data = module.predict(frozen[0], baseline=True)[0]
        else:
            data = module.run(baseline=True)
        _save(out, key, _clean(data))
        _check(_sha((out / (key + ".json")).read_bytes()) == old["first"][key],
               "original predictions changed for " + key)
    return old


def _argument_requirement(row):
    return dict(target=row["target"]["byteOffset"], pairs=[
        dict(parameter=param["byteOffset"], source=row["origins"][key]["byteOffset"])
        for param, key in zip(row["parameters"], row["expected"], strict=True)
    ])


def _origins(out, key, module, rows):
    data = _clean(module.run())
    grades = Counter()
    for x, row in zip(rows, data["rows"], strict=True):
        _check(row["key"] == x["key"] and row["group"] == x["group"], "changed call identities")
        file = x["file"]
        pos = x["call"]["byteOffset"]
        q = "argument_origins", file, {file: x["source"]}, (pos["start"], pos["end"])
        plain = _public(*q)
        observed = _public(*q, _argument_requirement(x))
        _check(row["plain"] == plain and row["contract"] == observed, "inconsistent argument observations")
        for label, value in (("plain", plain), ("contract", observed)):
            grade, _ = argument_origins.score(x, value, label == "contract")
            _check(grade == row[label + "Grade"], "inconsistent argument score")
        grades[row["contractGrade"]] += 1
    _save(out, key, data)
    return dict(outcomes=grades, access={"public": len(rows)}, slots=data["knownSlots"],
                inventory=data["inventory"], groups=data["grades"])


def _extensions(out, key, module, rows):
    data = _clean(module.run("public", rows))
    selected_effects = []
    for case, row in zip(rows, data["answers"], strict=True):
        file, source, start, end = case["query"]
        checks = []
        for required, effect in zip(("zero", "sign"), row["effects"], strict=True):
            observed = _public("extensions", file, {file: source}, (start, end), dict(required=required))
            result = observed.pop("comparison", None)
            _check(row["fact"] == observed and
                   result == (dict(required=required, effect=effect) if observed["complete"] else None),
                   "inconsistent required bit extension")
            checks.append(result)
        selected_effects.append(checks)
    _save(out, key, data)
    _save(out, key + "-assessed", selected_effects)
    scores = dict(data["scores"]["total"])
    scores.pop("selections")
    return dict(outcomes=scores, access={"public": len(rows)}, effects=data["effects"],
                conversions=data["conversionsSha256"])


def _text(out, key, module, frozen):
    inputs, labels = frozen
    data = _save(out, key, module.predict(inputs)[0])
    score = _save(out, key + "-score", module.score(labels, data))
    access, grades = Counter(), Counter()
    for query, item, grade in zip(inputs, data["rows"], score["rows"], strict=True):
        grades[grade["outcome"]] += 1
        if query["policy"] != "bound":
            _check(grade["outcome"] == "protected", "invalid requirement produced an answer")
            access["direct-only"] += 1
            continue
        arg = query["file"], *query["span"]
        view = Inspector({query["file"]: query["source"]})
        original_fact = view.at(*arg, facts="text_units")
        result = (view.measure_text(*arg, required_unit=query["required"]) if query["required"]
                  else original_fact)
        _check(view.at(*arg, facts="text_units") == original_fact, "text unit requirement leaked")
        fact = result["facts"]["text_units"]
        if "missing" in item:
            _check(not fact["complete"], "claim on missing selection")
            access["unavailable"] += 1
        else:
            _check(fact == item["answer"], f"inconsistent text result at {query['id']}")
            access["public"] += 1
    return dict(outcomes=grades, access=access, groups=score["groups"])


def run(out):
    out = Path(out)
    _check(not out.exists() or not any(out.iterdir()), "use an empty output directory")
    out.mkdir(parents=True, exist_ok=True)
    locks, first = manifest()
    digest = engine_digest()
    summary = dict(schema=1, protocol=PROTOCOL, history=ORIGINAL, originalEngine=first["engine"],
                   engineSha256=digest, panels={}, sites=sum(v["sites"] for v in locks.values()))
    times = {}
    for key, lock in sorted(locks.items()):
        module = _MODULES[key]
        frozen = selected(key, lock)
        begin = perf_counter_ns()
        action = {portable_text: _text, portable_extensions: _extensions}.get(module, _origins)
        info = action(out, key, module, frozen)
        times[key] = perf_counter_ns() - begin
        _check(sum(info["outcomes"].values()) == lock["sites"] == sum(info["access"].values()),
               "unaccounted observations for " + key)
        summary["panels"][key] = info
    _check(digest == engine_digest(), "engine changed during replay")
    summary["evidence"] = {p.name: _sha(p.read_bytes()) for p in sorted(out.iterdir())}
    _write(out, "measurements", times)
    _write(out, "summary", summary)
    return summary


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--original", action="store_true")
    args = cli.parse_args()
    print(_json((original if args.original else run)(args.out)).decode().strip())
