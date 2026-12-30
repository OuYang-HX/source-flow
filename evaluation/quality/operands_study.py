"""Replay fixed question sets with the preceding engine, then inspect new options."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from evaluation.cwe.replay import engine_digest
from . import atlas, branch_probe, fresco_study as prior, operands_probe as probe
from .replay import _check, _json
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "operands"
PREVIOUS = "e0fa1170ddfd0412668eb672d1ad3db9710a2306ad3eb1f276b5f61556f6c33d"
_CHILD = prior._CHILD.replace("fresco_study import _control", "operands_study import _control")
SETS = probe.SCENARIOS + probe.OLD_CASES


def register():
    """Hash the complete inputs and labels before either engine observes any response."""
    return {name: probe.registration(name)[1] for name in probe.SCENARIOS}


def _control(folder, binary):
    _check(engine_digest() == PREVIOUS, "expected 0.74")
    folder.mkdir()
    observed = {}
    for name in SETS:
        packet = probe.capture(name, binary, baseline=True)
        observed[name] = branch_probe.save(folder / (name + ".json.gz"), packet)
    _check(engine_digest() == PREVIOUS, "baseline changed")
    atlas._save(folder / "controls.json", dict(engine=PREVIOUS, studies=observed))


def history():
    before = prior.metadata()[0]
    _check(before["engine"] == PREVIOUS, "expected the preceding edition")
    return {name: {k: row[k] for k in ("raw", "scores")} for name, row in before["studies"].items()}


def _replay(binary):
    result = history()
    for name, expected in result.items():
        packet = prior.probe.capture(name, binary)
        score = prior.probe.score(name, packet)
        _check(expected == dict(raw=atlas._hash(packet), scores=atlas._hash(score)), "changed history: " + name)
    return result


def collect(folder, controls, binary):
    control = read(controls / "controls.json")
    engine = engine_digest()
    _check(engine != PREVIOUS == control["engine"] and set(control["studies"]) == set(SETS), "different controls")
    folder.mkdir()
    atlas._save(folder / "controls.json", control)
    rules = folder / "rules"
    rules.mkdir()
    previous = _replay(binary)
    summary = {}
    for name in SETS:
        hashes = {}
        for filename, raw in probe.selectors(name).items():
            path = rules / filename
            with path.open("xb") as handle:
                handle.write(raw)
            hashes[filename] = digest(path)
        packet = probe.capture(name, binary)
        checksum = branch_probe.save(folder / (name + ".json.gz"), packet)
        old = branch_probe.load(controls / (name + ".json.gz"), control["studies"][name])
        _check(_json(old) == _json(probe.earlier.legacy(packet)), "different original request: " + name)
        results = probe.score(name, packet)
        summary[name] = dict(raw=checksum, scores=atlas._hash(results), rules=hashes)
        print(name, checksum, flush=True)
    _check(engine_digest() == engine, "engine changed during capture")
    atlas._save(folder / "checks.json", dict(engine=engine, studies=summary, history=previous,
                controls=atlas._hash(control), registration=digest(probe.REGISTER)))


def capture(before, folder, binary):
    with TemporaryDirectory() as tmp:
        controls = Path(tmp) / "controls"
        subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", "-c", _CHILD, before.resolve(),
                        HERE.parents[1], controls.resolve(), binary.resolve()], check=True)
        collect(folder, controls, binary)


def metadata(folder=ROOT):
    checks, control = read(folder / "checks.json"), read(folder / "controls.json")
    _check(control["engine"] == PREVIOUS != checks["engine"] and history() == checks["history"]
           and atlas._hash(control) == checks["controls"]
           and set(control["studies"]) == set(checks["studies"]) == set(SETS)
           and digest(probe.REGISTER) == checks["registration"], "changed study materials")
    return checks, control


def load(folder, name, checks):
    _check(name in SETS, "unexpected panel")
    return branch_probe.load(folder / (name + ".json.gz"), checks["studies"][name]["raw"])


def observations(folder=ROOT):
    checks, control = metadata(folder)
    results = {}
    for name in SETS:
        info = checks["studies"][name]
        files = probe.selectors(name)
        _check(set(files) == set(info["rules"]), "different selectors")
        for filename, data in files.items():
            path = folder / "rules" / filename
            _check(path.read_bytes() == data and digest(path) == info["rules"][filename], "changed locator")
        packet = load(folder, name, checks)
        _check(atlas._hash(probe.earlier.legacy(packet)) == control["studies"][name], "different control")
        scores = probe.score(name, packet)
        _check(atlas._hash(scores) == info["scores"], "changed grading: " + name)
        results[name] = scores
    return results


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    modes = cli.add_subparsers(dest="mode", required=True)
    live = modes.add_parser("capture")
    for key in ("before", "out", "binary"):
        live.add_argument("--" + key, type=Path, required=True)
    check = modes.add_parser("check")
    check.add_argument("--folder", type=Path, default=ROOT)
    check.add_argument("--study", choices=SETS)
    args = cli.parse_args(argv)
    if args.mode == "capture":
        capture(args.before, args.out, args.binary)
    else:
        reports = observations(args.folder)
        print(json.dumps(reports[args.study] if args.study else {k: v["total"] for k, v in reports.items()},
                         sort_keys=True, ensure_ascii=False))


if __name__ == "__main__":
    main()
