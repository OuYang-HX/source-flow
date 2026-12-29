"""Verify byte-exact public facts against fixed classroom selections and upstream lint tests."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
from time import perf_counter_ns

from jstring import Inspector
from evaluation.cwe.replay import engine_digest
from . import (binding_paths as bindings, copy_members as copies, ecma_effects_oracle as effects,
               ecma_writes as writes, event_order as order, positional_origins as origins,
               public_java_writes as java, public_js_writes as js, public_python_bindings as python,
               public_sql_lint as sql, sql_projection_oracle as projection, text_comparison as text)
from .replay import _check, _json, _write
from .structural import _public, _save, _sha
from . import public_cpp_members as cpp

CONTROL = Path(__file__).resolve().parent / "controls" / "selected"
LOCK = "b469307664ac91d9bc86247ccc5476ad2f968b4050b635a69a4f7ddc4c3816e5"
CPP_LOCK = "0850dcf20ae7c6a2af7154e54125c5518fd2dd65d01fd875eeecc57195b15856"
_MODULES = (bindings, copies, effects, writes, order, origins, java, js, python, sql, projection, text)


def manifest(directory=None):
    _check(_sha(Path(cpp.__file__).read_text(encoding="utf-8").encode()) == CPP_LOCK,
           "changed independent LLVM protocol")
    raw = (CONTROL / "lock.json").read_bytes()
    _check(_sha(raw) == LOCK, "changed selection controls")
    locks = json.loads(raw)
    modules = {m.__name__.split(".")[-1]: m for m in _MODULES}
    _check(modules.keys() == locks["protocols"].keys() == locks["primary"].keys() | locks["external"].keys(),
           "missing selection protocol")
    for name, module in modules.items():
        digest = _sha(Path(module.__file__).read_text(encoding="utf-8").encode())
        _check(digest == locks["protocols"][name], "changed protocol for " + name)
        spec = (locks["primary"] if name in locks["primary"] else locks["external"])[name]
        for key in ("inputs", "labels", "frozen"):
            if key in spec:
                _check(spec[key] == getattr(module, key.upper()), "changed registration for " + name)
    if directory is not None:
        for filename, digest in locks["files"].items():
            _check(_sha((Path(directory) / filename).read_bytes()) == digest, "changed fixture " + filename)
    return locks


def _drop(data, *keys):
    return {name: value for name, value in data.items() if name not in keys}


def _pair(module):
    inputs, labels = module.freeze()
    _check(module.digest(inputs) == module.INPUTS and module.digest(labels) == module.LABELS,
           "changed generated selection")
    return inputs, labels


def _classroom(out):
    result = {}
    queries, labels = _pair(writes)
    packet = _save(out, "ecma_writes", writes._predict(queries, Inspector)[0])
    scores = _save(out, "ecma_writes-score", writes.score(labels, packet))
    result["ecma_writes"] = dict(sites=len(queries), outcomes=Counter(r["outcome"] for r in scores["rows"]))

    queries, labels = _pair(effects)
    packet = _save(out, "ecma_effects_oracle", effects._query(queries, Inspector))
    scores = _save(out, "ecma_effects_oracle-score", effects.score(queries, labels, packet))
    result["ecma_effects_oracle"] = dict(sites=len(queries), outcomes=scores["outcomes"],
                                          exact=scores["exactByConditions"], evidence=scores["evidence"])

    data = _save(out, "binding_paths", _drop(bindings.run(), "timesMs"))
    result["binding_paths"] = dict(sites=len(bindings.cases()), grades=data["grades"],
                                   outcomes=data["grades"][bindings.NEW], conditional=data["conditional"])
    for cohort in ("original", "explicit"):
        key = "sql_projection_oracle" + ("" if cohort == "original" else "-paired")
        meta, queries = projection.frozen(cohort)
        first = projection.predict(queries, Inspector, "sql_projection")
        other = projection.predict(queries, Inspector, "sql_projection", reverse=True)
        _check(first["rows"] == other["rows"], "unstable projection evidence")
        payload = _save(out, key, dict(_drop(first, "timesMs", "reverse"), engineSha256=engine_digest()))
        scores = _save(out, key+"-score", projection.score(meta, payload))
        _check(not scores["extras"], "extra projection answers")
        result[key] = dict(sites=len(queries), outcomes=scores["totals"])
    return result


def _public_origins(x):
    name, file, source = "argument_origins", x["file"], x["sources"]
    target = dict(x["target"]["byteOffset"])
    if x["target"]["file"] != file:
        target["file"] = x["target"]["file"]
    pairs = [dict(parameter=p["byteOffset"], source=x["origins"][s]["byteOffset"])
             for p, s in zip(x["parameters"], x["expected"], strict=True)]
    pos = x["call"]["byteOffset"]
    q = name, file, source, (pos["start"], pos["end"])
    return dict(plain=_public(*q), contract=_public(*q, dict(target=target, pairs=pairs)))


def _contracts(out):
    panels = {}
    answers = _save(out, "positional_origins", _drop(origins.run("candidate"), "elapsedMs"))
    samples = origins.cases()
    for x, row in zip(samples, answers["rows"], strict=True):
        _check(row["key"] == x["key"], "changed call identity")
        for key, fact in _public_origins(x).items():
            _check(fact == row[key] and origins.score(x, fact, key == "contract")[0] == row[key+"Grade"],
                   "public argument origins differ from the direct call")
    panels["positional_origins"] = dict(sites=len(samples), known=answers["knownSlots"],
                                        groups=answers["grades"],
                                        outcomes=Counter(r["contractGrade"] for r in answers["rows"]))

    data = _save(out, "text_comparison", _drop(text.measure(), "timesMs", "reverse"))
    examples = {x["key"]: x for x in text.frozen()}
    for row in data["rows"]:
        x = examples[row["key"]]
        q = "text_comparison", x["file"], {x["file"]: x["source"]}, x["span"]
        _check(row["answer"] == dict(observation=_public(*q), contracted=_public(*q, {"required": "full-text"})),
               "public comparison scope differs from direct evidence")
    panels["text_comparison"] = dict(sites=len(examples), outcomes=data["totals"])

    for key, module in (("event_order", order), ("copy_members", copies)):
        inputs, labels = _pair(module)
        data = _save(out, key, module.predict(inputs, baseline=False)[0])
        scores = _save(out, key+"-score", module.score(labels, data))
        access = Counter()
        for x, row in zip(inputs, data["rows"], strict=True):
            _check(row["id"] == x["id"], "changed selected location")
            file = x["file"]
            if module is copies:
                site = x["byteOffset"]
                q = (site["start"], site["end"])
                fact = _public(key, file, {file: x["source"]}, q)
                _check(fact == row["fact"], "copy member mismatch")
            elif x["policy"] in {"absent", "bound"}:
                contract = (dict(predecessor=dict(start=x["a"][0], end=x["a"][1]))
                            if x["policy"] == "bound" else None)
                fact = _public(key, file, {file: x["source"]}, x["b"], contract)
                _check(fact == row["answer"], "order contract mismatch")
            else:
                # Cross-tree identities and intentionally malformed direct
                # objects have no public JSON representation.
                _check(row["answer"]["status"] == "unknown", "unsafe direct contract")
                access["direct-only"] += 1
                continue
            access["public"] += 1
        outcomes = scores["outcomes"] if module is copies else scores["order"]["counts"]
        panels[key] = dict(sites=len(inputs), outcomes=outcomes, access=access,
                           expected=Counter(str(label["complete"]) if module is copies else label["status"]
                                            for label in labels))
    return panels


class _Paths:
    """Feed the wider path query to exactly the published JS 'uses' grader."""

    def __init__(self, sources):
        self.view = Inspector(sources)

    def at(self, *args, facts):
        if facts != "uses":
            return self.view.at(*args, facts=facts)
        result = self.view.at(*args, facts="use_paths")
        result["facts"]["uses"] = result["facts"].pop("use_paths")
        return result


def _external(out, fixtures, digest):
    reports = {}
    p = fixtures / "js"
    queries, labels = js.freeze((p / "no-useless-assignment.js").read_bytes(), (p / "LICENSE").read_bytes())
    controls = None
    summary = {}
    for key, factory in (("uses", Inspector), ("use_paths", _Paths)):
        name = "public_js_writes-" + key
        payload = js.predict(queries, factory)
        payload["engine"] = digest
        data = _save(out, name, payload)
        score = _save(out, name + "-score", js.score(queries, labels, data))
        fixed = score["rows"]["obligations"]
        _check(controls is None or fixed == controls, "changed obligations control")
        controls = fixed
        summary[key] = score["totals"]["uses"]
        summary["obligations"] = score["totals"]["obligations"]
    reports["public_js_writes"] = dict(sites=sum(len(q["sites"]) for q in queries), cases=len(labels),
                                       facts=summary)
    p = fixtures / "python"
    baseline = python.evaluate(p, expected_engine=digest)
    for item in baseline["facts"].values():
        del item["firstMs"], item["repeatMs"]
    _save(out, "public_python_bindings-base", baseline)
    data = _save(out, "public_python_bindings", _drop(bindings.compare(p), "elapsedMs"))
    other = bindings.compare(p, reverse=True)
    _check(data["rows"] == other["rows"], "unstable public Python answers")
    stats = {k: v["labels"] for k, v in baseline["facts"].items()}
    stats[bindings.NEW] = data["labels"]
    reports["public_python_bindings"] = dict(sites=len(data["rows"]), cases=python.load_fixture(p)[1]["caseCount"],
                                             facts=stats, conditional=data["conditional"])

    inputs, labels = java.freeze(fixtures / "java")
    payload = java.predict(inputs, digest)[0]
    _check(payload == java.predict(inputs, digest, reverse=True)[0], "unstable public Java answers")
    data = _save(out, "public_java_writes", payload)
    report = _save(out, "public_java_writes-score", java.score(labels, data, digest))
    inventory = java.summary(inputs, labels)
    reports["public_java_writes"] = dict(sites=inventory["uniqueWrites"], cases=len(labels),
                                         facts=report["totals"], inventory=inventory)

    meta, tasks = sql.load_fixture(fixtures / "sql")
    packet = sql.predict(tasks, Inspector)
    _check(packet["rows"] == sql.predict(tasks, Inspector, reverse=True)["rows"], "unstable public SQL")
    data = _save(out, "public_sql_lint", dict(_drop(packet, "reverse", "totalMs"), engineSha256=digest))
    scores = _save(out, "public_sql_lint-score", sql.score(meta, data))
    reports["public_sql_lint"] = dict(sites=len(tasks), cases=scores["summary"]["counted"],
                                      observations=scores["summary"])
    return reports


def _llvm(out, fixtures, digest):
    # Separately registered after the four initial lint suites. The two
    # checks of each declaration and anonymized copies share one denominator.
    raw = fixtures / "cpp"
    queries, labels, inventory = cpp.freeze(raw)
    _check((cpp.digest(queries), cpp.digest(labels), cpp.digest(inventory)) ==
           (cpp.INPUTS, cpp.LABELS, cpp.INVENTORY), "changed C++ inventory")
    data = _save(out, "public_cpp_members", cpp.predict(raw, queries, "public", digest)[0])
    scores = _save(out, "public_cpp_members-score", cpp.score(labels, data))
    return dict(protocol=CPP_LOCK, inventory=cpp.summary(queries, labels, inventory), sites=len(queries),
                changes=scores["maskChanges"], original=_drop(scores["original"], "review"))


def run(out, fixtures):
    out, fixtures = Path(out), Path(fixtures)
    _check(not out.exists() or not any(out.iterdir()), "use an empty selection output directory")
    out.mkdir(parents=True, exist_ok=True)
    control = manifest(fixtures)
    digest = engine_digest()
    times = {}
    start = perf_counter_ns()
    panels = _classroom(out)
    times["classroomNs"] = perf_counter_ns() - start
    start = perf_counter_ns()
    panels.update(_contracts(out))
    times["contractNs"] = perf_counter_ns() - start
    paired = panels.pop("sql_projection_oracle-paired")
    _check(paired["sites"] == control["primary"]["sql_projection_oracle"]["paired"],
           "changed paired SQL denominator")
    start = perf_counter_ns()
    public = _external(out, fixtures, digest)
    llvm = _llvm(out, fixtures, digest)
    times["externalNs"] = perf_counter_ns() - start
    for group, reports in (("primary", panels), ("external", public)):
        _check(reports.keys() == control[group].keys(), "missing response group")
        for name, report in reports.items():
            _check(report["sites"] == control[group][name]["sites"], "changed denominator " + name)
            if group == "primary":
                _check(sum(report["outcomes"].values()) == report["sites"], "incomplete grades " + name)
            else:
                _check(report["cases"] == control[group][name]["cases"], "changed case count " + name)
    _check(digest == engine_digest() and manifest(fixtures) == control, "changed files during observations")
    summary = dict(schema=1, engineSha256=digest, lock=LOCK, panels=panels, paired=paired, external=public,
                   llvm=llvm,
                   primarySites=sum(r["sites"] for r in panels.values()),
                   externalSites=sum(r["sites"] for r in public.values()),
                   evidence={p.name: _sha(p.read_bytes()) for p in sorted(out.iterdir())})
    _write(out, "measurements", times)
    _write(out, "summary", summary)
    return summary


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--fixtures", type=Path, required=True)
    args = cli.parse_args()
    report = run(args.out, args.fixtures)
    print(_json(_drop(report, "external", "evidence")).decode().strip())
