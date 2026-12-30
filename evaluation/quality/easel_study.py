"""Grouped review of direct names, residual PR pairs and invocation witnesses."""
from __future__ import annotations

import argparse
from importlib import import_module
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from evaluation.cwe.replay import engine_digest
from . import atlas, branch_probe, finite_positions, trellis_study as last, easel_probe as probe
from .replay import _check, _json
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "easel"
PREVIOUS = "d1908189e014f9ae8e49c7f514d567bbeb4f33363701f0f14491b7fb8c0b42b5"
_CHILD = """
from pathlib import Path
import sys
base, current, folder, binary = map(Path, sys.argv[1:])
sys.path.insert(0, str(base))
import jstring
if Path(jstring.__file__).resolve().parent != base / 'jstring':
    raise ValueError('different baseline')
sys.path[0] = str(current)
from evaluation.quality.easel_study import _control
_control(folder, binary)
"""


def register():
    """Freeze digests of the independently supplied populations without consulting a solver."""
    data = {}
    for name in probe.SCENARIOS:
        module = import_module("." + name + "_cases", __package__)
        data[name] = dict(generator=digest(HERE / (name + "_cases.py")), hashes=module.registration())
    return data


def _control(folder, binary):
    _check(engine_digest() == PREVIOUS, "expected 0.72")
    folder.mkdir()
    data = {}
    for name in probe.SCENARIOS:
        packet = probe.capture(name, binary, baseline=True)
        data[name] = branch_probe.save(folder / (name + ".json.gz"), packet)
    _check(engine_digest() == PREVIOUS, "baseline changed")
    atlas._save(folder / "controls.json", dict(engine=PREVIOUS, studies=data))


def _history():
    old = last.metadata()[0]
    _check(old["engine"] == PREVIOUS, "unexpected preceding release")
    current = {name: {k: row[k] for k in ("raw", "scores")} for name, row in old["studies"].items()}
    ivory = atlas.metadata(atlas.ROOT)[0]["studies"]["ivory"]
    _check(len(current) == 3 and len(old["history"]) == 4, "incomplete history")
    return dict(current, **old["history"], ivory=ivory)


def _replay(binary):
    history = last._replay(binary)
    ivory = atlas.probe("ivory")
    packet = ivory.capture(binary)
    history["ivory"] = dict(raw=atlas._hash(packet), scores=atlas._hash(ivory.score(packet)))
    for name in last.probe.SCENARIOS:
        packet = last.probe.capture(name, binary)
        history[name] = dict(raw=atlas._hash(packet), scores=atlas._hash(last.probe.score(name, packet)))
    _check(history == _history(), "changed archived answers or scores")
    return history


def collect(folder, controls, binary):
    reference = read(controls / "controls.json")
    _check(reference["engine"] == PREVIOUS and set(reference["studies"]) == set(probe.SCENARIOS),
           "different controls")
    engine = engine_digest()
    _check(engine != PREVIOUS, "different engines required")
    folder.mkdir(parents=True)
    atlas._save(folder / "controls.json", reference)
    history = _replay(binary)
    summaries, additions = {}, []
    for name in probe.SCENARIOS:
        rules = folder / (name + ".yml")
        rules.write_bytes(finite_positions.render(probe.rules(name)))
        old = branch_probe.load(controls / (name + ".json.gz"), reference["studies"][name])
        packet = probe.capture(name, binary)
        _check(_json(last.probe.legacy(packet)) == _json(old), "changed control: " + name)
        raw = branch_probe.save(folder / (name + ".json.gz"), packet)
        score = probe.score(name, packet)
        if name == "canvas":
            additions = probe.project(score)
        record = dict(raw=raw, scores=atlas._hash(score), rules=digest(rules))
        if name in {"border", "canvas"}:
            record["audit"] = branch_probe.save(folder / (name + "-audit.json.gz"), probe.audit(name, packet))
        summaries[name] = record
        print(name, raw, flush=True)
    earlier = probe.revisit()
    atlas._save(folder / "projection.json", additions)
    atlas._save(folder / "revisit.json", earlier)
    _check(engine_digest() == engine, "engine changed")
    atlas._save(folder / "checks.json", dict(engine=engine, studies=summaries, history=history,
                                             controls=atlas._hash(reference), projection=atlas._hash(additions),
                                             revisit=atlas._hash(earlier),
                                             registration=digest(probe.ROOT / "registration.json")))


def capture(before, folder, binary):
    with TemporaryDirectory() as tmp:
        controls = Path(tmp) / "controls"
        subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", "-c", _CHILD, before.resolve(),
                        HERE.parents[1], controls.resolve(), binary.resolve()], check=True)
        collect(folder, controls, binary)


def metadata(folder=ROOT):
    checks, old = read(folder / "checks.json"), read(folder / "controls.json")
    prior = last.metadata()[0]
    _check(prior["engine"] == old["engine"] == PREVIOUS != checks["engine"] and
           _history() == checks["history"] and atlas._hash(old) == checks["controls"] and
           set(old["studies"]) == set(checks["studies"]) == set(probe.SCENARIOS) and
           digest(probe.ROOT / "registration.json") == checks["registration"] and
           digest(folder / "projection.json") == checks["projection"] and
           digest(folder / "revisit.json") == checks["revisit"], "wrong release")
    return checks, old


def load(folder, name, checks):
    _check(name in probe.SCENARIOS, "unexpected panel")
    return branch_probe.load(folder / (name + ".json.gz"), checks["studies"][name]["raw"])


def observations(folder=ROOT):
    checks, old = metadata(folder)
    results = {}
    for name in probe.SCENARIOS:
        info = checks["studies"][name]
        path = folder / (name + ".yml")
        _check(digest(path) == info["rules"] and path.read_bytes() == finite_positions.render(probe.rules(name)),
               "different rules")
        packet = load(folder, name, checks)
        _check(atlas._hash(last.probe.legacy(packet)) == old["studies"][name], "different controls")
        scores = probe.score(name, packet)
        _check(atlas._hash(scores) == info["scores"], "different grades")
        if name in {"border", "canvas"}:
            audit = branch_probe.load(folder / (name + "-audit.json.gz"), info["audit"])
            _check(_json(audit) == _json(probe.audit(name, packet)), "different independent tracing")
        if name == "canvas":
            _check(read(folder / "projection.json") == probe.project(scores), "different eligibility")
        results[name] = scores
    earlier = read(folder / "revisit.json")
    _check(earlier == json.loads(_json(probe.summary(
        "surround", earlier["records"], earlier["positions"], earlier["targets"]))), "different prior review")
    _check(earlier["targets"] == len(earlier["records"]) == 176, "missing prior pairs")
    return dict(results, revisit=earlier)


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    modes = cli.add_subparsers(dest="mode", required=True)
    live = modes.add_parser("capture")
    for key in ("before", "out", "binary"):
        live.add_argument("--" + key, type=Path, required=True)
    check = modes.add_parser("check")
    check.add_argument("--folder", type=Path, default=ROOT)
    check.add_argument("--study", choices=(*probe.SCENARIOS, "revisit"))
    args = cli.parse_args(argv)
    if args.mode == "capture":
        capture(args.before, args.out, args.binary)
    else:
        rows = observations(args.folder)
        print(json.dumps(rows[args.study] if args.study else {k: v["total"] for k, v in rows.items()},
                         sort_keys=True, ensure_ascii=False))


if __name__ == "__main__":
    main()
