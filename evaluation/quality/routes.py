"""Separate path, identity and binding exercises from public comparison panels.

Never import or run a selected source. No label, expected result or file name
from the scorer enters the engine. Timing stays outside the signed replies.
"""
from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path
from time import perf_counter_ns

from jstring import Inspector
from evaluation.cwe.replay import engine_digest
from . import (assertion_paths as assertions, declaration_binding as declarations,
               event_protocol as events, exception_routes as exceptions, lifecycle,
               module_bindings as modules, object_paths as objects, route_anchors)
from .replay import _check, _json, _write
from .structural import _save, _sha

PROTOCOLS = {
    "route_anchors": "20214b1bdcf0bb7ae4a6f85066367271e13e95a0bba5fde0baccff0d90f9f567",
    "assertion_paths": "3778e0b156cdcf5e8bac05e6f67075d996a45c71c8be987ebd2f954d3e1f3c96",
    "event_protocol": "d08ac433377cd97f39fa2ca9fb7778b1ed979161a0a7fae12e0f9afff4580594",
    "object_paths": "3fffd6a77f6d5a6dd49b91d13afc7df266253b1b739b6791ebd1561a45e80199",
    "module_bindings": "b68e4fb25ba3011001a11e36d1ae6ffc600a4d0772567bf7ab320f4e6abdb1e7",
    "declaration_binding": "8326c756e7d6855342efef5533dbcd64f2c6df721fe6333aae43b57687b9f24d",
    "exception_routes": "0cb3d587f53aefd702ddec52f4d81f643fc0e11420498a6db6032cd83a63b03d",
    "lifecycle": "484e0d05371b437c392add9f08fe581c0c169b84b6cfde13cd88ee9160bcb4aa",
}
LIFECYCLE = "512f5f9f4729433e6cf4fdc422abd8b527c8fda63f472d5afc7bda1c1f6582ab"
DECLARATIONS = "94c5540778c257ba3da109ccec9b904356e16992829fca0deaa3a0988dab42f0"
REFERENCES = {"0.19": objects.BASELINE, "0.20": exceptions.BASELINE}


def manifest():
    hashes = {m.__name__.split(".")[-1]: _sha(Path(m.__file__).read_text(encoding="utf-8").encode())
              for m in (events, assertions, objects, declarations, exceptions, modules, lifecycle, route_anchors)}
    _check(hashes == PROTOCOLS, "changed route protocol")
    _check(objects.BASELINE == events.BASE and exceptions.BASELINE == assertions.BASE, "changed baseline")
    panel = dict(lifecycle=lifecycle.inventory(), module_bindings=modules.inventory(modules.cases()))
    _check(_sha(_json(panel["lifecycle"])) == LIFECYCLE, "changed lifecycle contract")
    for key, m in (("event_protocol", events), ("assertion_paths", assertions)):
        queries, labels = m.freeze()
        panel[key] = m.summary(queries, labels)
        _check((panel[key]["inputs"], panel[key]["labels"]) == (m.INPUTS, m.LABELS), "changed "+key)
    for key, m in (("object_paths", objects), ("exception_routes", exceptions)):
        spec = m.inventory()
        panel[key] = dict(inputs=spec["sha256"], total=len(spec["rows"]))
    rows = declarations.examples()
    _check(_sha(declarations.encode(rows)) == DECLARATIONS, "changed imported call protocol")
    panel["declaration_binding"] = dict(inputs=DECLARATIONS, total=sum(not x["history"] for x in rows))
    selectors = dict(sources=_sha(_json(route_anchors.population())), rules=_sha(route_anchors.render()))
    _check(selectors["rules"] == "80705a8d82fbf87dfb350b82350007e4da2acb4ee0192896acd7459cf2c06815"
           and selectors["sources"] == "e6dc3bf1d0eed873fe5e26df78c2ef509530e24ebc4d6164cd909247059a3748",
           "changed observation selection")
    return dict(protocols=hashes, registration=panel, selectors=selectors)


def _paired(out, name, fn, times):
    first, last = fn(reverse=False), fn(reverse=True)
    for flag, reply in enumerate((first, last)):
        _check(reply.pop("reverse") is bool(flag), "order check failed")
        meter = "timesMs" if "timesMs" in reply else "times"
        times[name+("-reverse" if flag else "")] = reply.pop(meter)
    _check(_json(first) == _json(last), "traversal order changed "+name)
    data = _save(out, name, first)
    return {k: v for k, v in data.items() if k not in {"rows", "history", "reports"}}


def _public(view, name, q):
    file, p = q["file"], q["target"]
    args = file, p["start"], p["end"]
    if name == "assertion_paths":
        if q["inputs"] is None:
            return view.at(*args, facts=name)["facts"][name]
        contract = {"inputs": q["inputs"]}
    else:
        sites = [dict(site, next=step) for site, step in zip(q["events"], q["transitions"], strict=True)]
        contract = dict(events=sites, initial=q["initial"], phase=q["phase"], allowed=q["allowed"])
    return view.assess(*args, fact=name, contract=contract)["facts"][name]


def _exposure(name, q, row):
    if "fact" not in row:
        _check(row.get("missing") == "source-rejected", "missing typed result")
        return "source-rejected"
    fact = row["fact"]
    _check(_json(fact) == _json(row["repeat"]), "nonidentical repeat")
    if q["policy"] not in {"bound", "ordinary"}:
        _check(not fact["complete"], "bad typed contract accepted")
        return "typed-only"
    if name == "event_protocol" and len(q["events"]) != len(q["transitions"]):
        # JSON binds every transition to its own statement. The typed
        # interface is the only one that can represent misaligned arrays.
        _check(not fact["complete"], "missing transition accepted")
        return "misaligned-table"
    view = Inspector({q["file"]: q["source"]})
    try:
        reply = _public(view, name, q)
    except ValueError as exc:
        _check(not fact["complete"], "public API rejected a supported query")
        return "rejected/"+str(exc)
    _check(_json(reply) == _json(fact), "different answers via public API")
    return "public"


def expand(module, packet):
    """Recover verified, byte-identical repeated answers for the frozen scorer."""
    answer = dict(packet, rows=[dict(r, repeat=r["fact"]) if "fact" in r else r for r in packet["rows"]])
    checksum = answer.pop("uncompressed")
    _check(module.digest(answer) == checksum, "uncompressed protocol result differs")
    return answer


def _paths(out, name, module, times, old):
    queries, labels = module.freeze()
    answers, times[name] = module.predict(queries, old)
    scores = module.score(labels, answers)
    exposed = None
    if not old:
        access = [_exposure(name, q, a) for q, a in zip(queries, answers["rows"], strict=True)]
        _save(out, name+"-access", access)
        exposed = Counter(access)
        checksum = module.digest(answers)
        for row in answers["rows"]:
            row.pop("repeat", None)
        answers["uncompressed"] = checksum
    packet = _save(out, name, answers)
    _check(module.score(labels, packet if old else expand(module, packet)) == scores,
           "on-disk grades differ")
    return dict(access=exposed, score=scores)


def _binding(out, old):
    name = "call_binding" if old else "declaration_binding"
    rows = _save(out, name, declarations.assess(name))
    for q, r in zip(declarations.examples(), rows, strict=True):
        _check(q["tag"] == r["tag"] and declarations.grade(q, r["answer"]) == r["grade"],
               "changed binding response")
    return declarations.summary(rows, "grade")


def run(out: Path, *, pointer=None, mypy=None, reference=None):
    out = Path(out)
    _check(not out.exists() or not any(out.iterdir()), "use a new output directory")
    engine = engine_digest()
    _check(reference is None or REFERENCES.get(reference) == engine, "expected reference sources")
    _check(reference is not None or (pointer and mypy), "both external directories are required")
    out.mkdir(parents=True, exist_ok=True)
    lock, timings = manifest(), {}
    old = reference is not None
    started = perf_counter_ns()
    panels, external = {}, {}
    if reference != "0.20":
        for key in (("aliases", "identities") if old else ("object_paths",)):
            panels[key] = _paired(out, key, lambda reverse: objects.measure(key, reverse), timings)
        panels["event_protocol"] = _paths(out, "event_protocol", events, timings, old)
    if reference != "0.19":
        panels["exception_routes"] = _paired(
            out, "exception_routes", lambda reverse: exceptions.measure(baseline=old, reverse=reverse), timings)
        panels["assertion_paths"] = _paths(out, "assertion_paths", assertions, timings, old)
        panels["declaration_binding"] = _binding(out, old)
        for name in (("binding", "binding_paths") if old else ("module_bindings",)):
            panels[name] = _save(out, name, modules.run(name))["grades"]
    if not old:
        before = perf_counter_ns()
        panels["anchors"] = route_anchors.observe(out)
        timings["anchorsWallNs"] = perf_counter_ns()-before
        packet = lifecycle.run()
        _check(_sha(_json(packet["registration"])) == LIFECYCLE, "changed rehearsal")
        _save(out, "lifecycle", packet)
        panels["lifecycle"] = packet["outcomes"]
        external["pointer"] = _paired(out, "pointer", lambda reverse: objects.replay(pointer, reverse), timings)
        responses = modules.compare(mypy)
        _check(responses == modules.compare(mypy, reverse=True), "mypy traversal changed")
        _save(out, "mypy", responses)
        external["mypy"] = {k: v for k, v in responses.items() if k != "rows"}
    timings["wallNs"] = perf_counter_ns() - started
    _check(engine == engine_digest() and manifest() == lock, "source or exercises changed")
    summary = dict(schema=1, reference=reference, engineSha256=engine, lock=lock,
                   panels=panels, external=external,
                   evidence={p.name: _sha(p.read_bytes()) for p in sorted(out.iterdir())})
    _write(out, "measurements", timings)
    _write(out, "summary", summary)
    return summary


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--pointer", type=Path)
    cli.add_argument("--mypy", type=Path)
    cli.add_argument("--reference", choices=tuple(REFERENCES))
    args = cli.parse_args()
    report = run(**vars(args))
    print(_json({k: v for k, v in report.items() if k not in {"lock", "evidence"}}).decode().strip())
