"""Collect and recount one release batch without executing any of the input programs.

The old interpreter sees the same questions and selectors but loads jstring
from a separate, pinned checkout. Only the harness comes from this tree.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
from importlib import import_module
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from evaluation.cwe.replay import engine_digest
from . import branch_probe
from .replay import _check, _json
from .scaling import HERE, read

ROOT = HERE / "results" / "atlas"
PREVIOUS = "3efc23609d0619a909bd364075358dfa7872623fa6fd91be9f5a41acff350296"
STUDIES = ("sienna", "mica", "cobalt", "azurite", "vellum", "papyrus",
           "chapter", "sketch", "mosaic", "tempera", "ivory")
CELLS = {"mica": 1094, "vellum": 1091, "chapter": 1110, "mosaic": 1067, "ivory": 1101}


def _save(path, data):
    with path.open("xb") as stream:
        stream.write(_json(data))


def _hash(data):
    return sha256(_json(data)).hexdigest()


def probe(name):
    _check(name in STUDIES, "unexpected study")
    return import_module("." + name + "_probe", __package__)


def _query(name, binary, corpus, *, baseline):
    args = (binary, corpus) if name == "sienna" else (binary,)
    return probe(name).capture(*args, baseline=baseline)


def _control(folder, binary, corpus):
    _check(engine_digest() == PREVIOUS, "expected the pinned pre-batch engine")
    values = {}
    for name in STUDIES:
        result = _query(name, binary, corpus, baseline=True)
        values[name] = branch_probe.save(folder / (name + ".json.gz"), result)
        print(name, "control", values[name], flush=True)
    _check(engine_digest() == PREVIOUS, "control changed during capture")
    _save(folder / "controls.json", dict(engine=PREVIOUS, studies=values))


_CHILD = """
from pathlib import Path
import sys
before, current, out, binary, corpus = map(Path, sys.argv[1:])
sys.path.insert(0, str(before))
import jstring
if Path(jstring.__file__).resolve().parent != before / 'jstring':
    raise ValueError('unexpected engine path')
sys.path[0] = str(current)
from evaluation.quality.atlas import _control
_control(out, binary, corpus)
"""


def control(folder, before, binary, corpus):
    folder.mkdir(parents=True)
    command = [sys.executable, "-I", "-B", "-X", "utf8", "-c", _CHILD, before.resolve(),
               HERE.parents[1].resolve(), folder.resolve(), binary.resolve(), corpus.resolve()]
    subprocess.run(command, check=True)


def _compare(name, packet, prior):
    _check(_hash(probe(name).legacy(packet)) == prior, name + " changed a control answer")


def _project(name, report):
    if name not in CELLS:
        return []
    cells = probe(name).project(report)
    _check(all(r["cwe"] == CELLS[name] and min(r["positive"], r["negative"]) > 0
               for r in cells), "unexpected classroom evidence")
    return cells


def _projection(rows):
    cells = sorted(rows, key=lambda r: (r["cwe"], r["language"]))
    _check(len(cells) == len({(r["cwe"], r["language"]) for r in cells}), "duplicate classroom claim")
    return cells


def _controls(folder):
    controls = read(folder / "controls.json")
    _check(controls.get("engine") == PREVIOUS and set(controls.get("studies", ())) == set(STUDIES),
           "different pre-batch population")
    return controls


def _extra():
    from . import line_exchange, papyrus_sweep
    return dict(interactive=line_exchange.observe(), development=papyrus_sweep.measure())


def _summary(name, packet):
    report = probe(name).score(packet)
    cells = _project(name, report)
    return _hash(report), cells


def collect(folder, controls, binary, corpus):
    """Check every earlier answer before scoring. Keep both sides in the same packet."""
    reference = _controls(controls)
    engine = engine_digest()
    _check(engine != PREVIOUS, "expected a second engine")
    folder.mkdir(parents=True)
    records, cells = {}, []
    for name in STUDIES:
        packet = _query(name, binary, corpus, baseline=False)
        prior = reference["studies"][name]
        old = branch_probe.load(controls / (name + ".json.gz"), prior)
        _check(_json(old) == _json(probe(name).legacy(packet)), name + " different control")
        del old
        raw = branch_probe.save(folder / (name + ".json.gz"), packet)
        scores, entries = _summary(name, packet)
        cells.extend(entries)
        records[name] = dict(raw=raw, scores=scores)
        print(name, "answers", raw, "cells", len(entries), flush=True)
        del packet
    checks = dict(engine=engine, studies=records, controls=_hash(reference), extra=_extra())
    _check(engine_digest() == engine, "engine changed during capture")
    _save(folder / "controls.json", reference)
    _save(folder / "projection.json", _projection(cells))
    _save(folder / "checks.json", checks)
    return checks


def metadata(folder):
    records = read(folder / "checks.json")
    controls = _controls(folder)
    _check(records["engine"] != PREVIOUS and set(records["studies"]) == set(STUDIES)
           and records["controls"] == _hash(controls), "changed batch")
    return records, controls


def packet(folder, name, records):
    _check(name in STUDIES, "unexpected study")
    return branch_probe.load(folder / (name + ".json.gz"), records["studies"][name]["raw"])


def observations(folder=ROOT):
    """Rebuild every score and the projection offline, including all non-successes."""
    records, controls = metadata(folder)
    cells, results = [], {}
    for name in STUDIES:
        item = packet(folder, name, records)
        _compare(name, item, controls["studies"][name])
        report = probe(name).score(item)
        _check(_hash(report) == records["studies"][name]["scores"], name + " different score")
        cells.extend(_project(name, report))
        results[name] = report
        del item
    _check((folder / "projection.json").read_bytes() == _json(_projection(cells)),
           "different classroom claims")
    return results


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="mode", required=True)
    live = commands.add_parser("capture")
    for option in ("before", "binary", "corpus", "out"):
        live.add_argument("--" + option, type=Path, required=True)
    offline = commands.add_parser("check")
    offline.add_argument("--folder", type=Path, default=ROOT)
    offline.add_argument("--study", choices=STUDIES)
    args = parser.parse_args(argv)
    if args.mode == "capture":
        with TemporaryDirectory() as scratch:
            temp = Path(scratch) / "baseline"
            control(temp, args.before, args.binary, args.corpus)
            collect(args.out, temp, args.binary, args.corpus)
        return
    reports = observations(args.folder)
    if args.study:
        print(json.dumps(reports[args.study], sort_keys=True, ensure_ascii=False))
    else:
        print(json.dumps({k: _hash(v) for k, v in reports.items()}, sort_keys=True))


if __name__ == "__main__":
    main()
