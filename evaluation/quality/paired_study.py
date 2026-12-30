"""One controlled release for paired questions. No target is compiled or executed."""
from __future__ import annotations

import argparse
from importlib import import_module
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from evaluation.cwe.replay import engine_digest
from . import atlas, branch_probe, scaling
from .replay import _check, _json

ROOT = scaling.HERE / "results" / "paired"
PREVIOUS = "fca76f3e68173429a919312c5d36d10f4d3e6b7a7ec75fcc02ac32ae7e7459c3"
STUDIES = ("folio", "sheets", "swatches", "ports")
_CHILD = """
from pathlib import Path
import sys
before, current, out, binary = map(Path, sys.argv[1:])
sys.path.insert(0, str(before))
import jstring
if Path(jstring.__file__).resolve().parent != before / 'jstring':
    raise ValueError('unexpected engine path')
sys.path[0] = str(current)
from evaluation.quality.paired_study import _control
_control(out, binary)
"""


def probe(name):
    _check(name in STUDIES, "unexpected question group")
    return import_module("." + name + "_probe", __package__)


def _control(folder, binary):
    _check(engine_digest() == PREVIOUS, "expected previous engine")
    folder.mkdir()
    records = {}
    for name in STUDIES:
        outputs = probe(name).capture(binary, baseline=True)
        records[name] = branch_probe.save(folder / (name + ".json.gz"), outputs)
    _check(engine_digest() == PREVIOUS, "baseline changed")
    atlas._save(folder / "controls.json", dict(engine=PREVIOUS, studies=records))


def _history(binary, corpus):
    previous, controls = atlas.metadata(atlas.ROOT)
    _check(previous["engine"] == PREVIOUS, "wrong release")
    captured = {}
    for name in atlas.STUDIES:
        current = atlas._query(name, binary, corpus, baseline=False)
        atlas._compare(name, current, controls["studies"][name])
        score = atlas.probe(name).score(current)
        entry = dict(raw=atlas._hash(current), scores=atlas._hash(score))
        _check(entry == previous["studies"][name], "prior response or score changed: " + name)
        captured[name] = entry
        del current, score
    return captured


def collect(folder, controls, binary, corpus):
    baseline = scaling.read(controls / "controls.json")
    _check(baseline["engine"] == PREVIOUS and set(baseline["studies"]) == set(STUDIES),
           "different baseline groups")
    engine = engine_digest()
    _check(engine != PREVIOUS, "expected two different engines")
    folder.mkdir(parents=True)
    history = _history(binary, corpus)
    records, cells = {}, []
    for name in STUDIES:
        study = probe(name)
        packet = study.capture(binary)
        old = branch_probe.load(controls / (name + ".json.gz"), baseline["studies"][name])
        _check(_json(old) == _json(study.legacy(packet)), "different prior answer: " + name)
        raw = branch_probe.save(folder / (name + ".json.gz"), packet)
        scores = study.score(packet)
        if name == "ports":
            cells.extend(study.project(scores))
        records[name] = dict(raw=raw, scores=atlas._hash(scores))
        print(name, raw, flush=True)
        del old, packet, scores
    _check(engine == engine_digest(), "engine changed")
    atlas._save(folder / "controls.json", baseline)
    atlas._save(folder / "projection.json", atlas._projection(cells))
    atlas._save(folder / "checks.json", dict(engine=engine, studies=records, history=history,
                                             controls=atlas._hash(baseline)))


def capture(before, folder, binary, corpus):
    with TemporaryDirectory() as tmp:
        controls = Path(tmp) / "prior"
        args = [sys.executable, "-I", "-B", "-X", "utf8", "-c", _CHILD, before.resolve(),
                scaling.HERE.parents[1], controls.resolve(), binary.resolve()]
        subprocess.run(args, check=True)
        collect(folder, controls, binary, corpus)


def metadata(folder=ROOT):
    checks = scaling.read(folder / "checks.json")
    baseline = scaling.read(folder / "controls.json")
    prior, _ = atlas.metadata(atlas.ROOT)
    _check(prior["engine"] == baseline["engine"] == PREVIOUS != checks["engine"]
           and prior["studies"] == checks["history"] and atlas._hash(baseline) == checks["controls"]
           and set(checks["studies"]) == set(baseline["studies"]) == set(STUDIES), "different batch")
    return checks, baseline


def load(folder, name, checks):
    _check(name in STUDIES, "unexpected question group")
    return branch_probe.load(folder / (name + ".json.gz"), checks["studies"][name]["raw"])


def observations(folder=ROOT):
    checks, baseline = metadata(folder)
    results = {}
    for name in STUDIES:
        study = probe(name)
        packet = load(folder, name, checks)
        _check(atlas._hash(study.legacy(packet)) == baseline["studies"][name], "different baseline")
        results[name] = study.score(packet)
        _check(atlas._hash(results[name]) == checks["studies"][name]["scores"], "changed score")
    cells = probe("ports").project(results["ports"])
    _check(_json(atlas._projection(cells)) == (folder / "projection.json").read_bytes(),
           "different published cells")
    return results


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    modes = cli.add_subparsers(dest="mode", required=True)
    live = modes.add_parser("capture")
    for option in ("before", "out", "binary", "corpus"):
        live.add_argument("--" + option, type=Path, required=True)
    check = modes.add_parser("check")
    check.add_argument("--folder", type=Path, default=ROOT)
    check.add_argument("--study", choices=STUDIES)
    opts = cli.parse_args(argv)
    if opts.mode == "capture":
        capture(opts.before, opts.out, opts.binary, opts.corpus)
    else:
        rows = observations(opts.folder)
        print(json.dumps(rows[opts.study] if opts.study else {k: v["total"] for k, v in rows.items()},
                         ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
