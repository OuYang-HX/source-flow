"""Batch costs. Keep changed questions separate from identical-work timing."""
from __future__ import annotations

import argparse
import gzip
import json
from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory

from . import atlas, benchmark, brush_cost, number_probe, scaling
from .palette_study import HOSTS
from .replay import _check, _json, engine_digest

SHARED = ("patina", "line", "glaze", "hue", "varnish")
CHOICES = tuple(name for name in atlas.STUDIES if name != "ivory")
CURRENT = Path(__file__).resolve().parents[2]


def _shared(name):
    _check(name in SHARED, "unexpected timing suite")
    return import_module("." + name + "_cost", __package__)


def _recount(folder, name, path, checks):
    engine = checks["engine"]
    if name in SHARED:
        return _shared(name).summarize(path, atlas.PREVIOUS, engine)
    study = atlas.probe(name)
    data = atlas.packet(folder, name, checks)
    jobs, expected, groups = study.workload(data)
    if name == "sienna":
        # The fixed Test262 source files are not redistributed. Verify the
        # exact work through the source digests and original timed jobs.
        ref = scaling.read(number_probe.ROOT / "checks.json")
        _check(brush_cost._digest(jobs) == ref["jobs"] and brush_cost._digest(groups) == ref["groups"],
               "different Number jobs")
        header = dict(version=1, pairs=24, engineSha256=engine, jobsSha256=ref["fullJobs"],
                      protocol="single-source-fact-v1", fact=study.TIMER.fact,
                      contracts=dict(before=study.OLD, after=study.NEW), answersSha256={})
        return brush_cost._summarize(path, jobs, expected, groups, header)
    return study.TIMER.summarize(path, jobs, expected, engine, groups)


def _measure(name, folder, checks, before, corpus, path):
    if name in SHARED:
        _shared(name).measure(path, before, CURRENT)
    else:
        study = atlas.probe(name)
        packet = atlas.packet(folder, name, checks)
        args = (corpus,) if name == "sienna" else ()
        jobs, _, _ = study.workload(packet, *args)
        study.TIMER.measure(path, jobs)


def _compress(path, target):
    with target.open("xb") as stream:
        stream.write(gzip.compress(path.read_bytes(), mtime=0))


def _session(folder, runs, *, before=None, corpus=None, pr=False):
    checks, _ = atlas.metadata(folder)
    live = before is not None
    if live:
        _check(engine_digest() == checks["engine"], "different engine")
        runs.mkdir(parents=True, exist_ok=True)
    shared, questions = {}, {}
    with TemporaryDirectory() as scratch:
        path = Path(scratch) / "sample.json"
        for name in SHARED + CHOICES:
            saved = runs / (name + ".json.gz")
            # A failed run can resume a whole suite only after revalidating
            # the raw samples. Never discard or replace a completed pair.
            if live and not saved.exists():
                _measure(name, folder, checks, before, corpus, path)
                _compress(path, saved)
            path.write_bytes(gzip.decompress(saved.read_bytes()))
            report = _recount(folder, name, path, checks)
            (shared if name in SHARED else questions)[name] = report
            path.unlink()
            if live:
                print(name, report["rawSha256"], flush=True)
    result = dict(sameRequests=shared, differentOptions=questions)
    if pr:
        saved = runs / "pr.json.gz"
        if live and not saved.exists():
            samples = [benchmark.compare(before, CURRENT) for _ in range(8)]
            atlas.branch_probe.save(saved, samples)
        result["pr"] = scaling.benchmark_times(json.loads(gzip.decompress(saved.read_bytes())))
    if live:
        _check(engine_digest() == checks["engine"], "engine changed during timing")
    return result


def measure(folder, out, before, corpus, *, pr=False):
    report = _session(folder, out, before=before, corpus=corpus, pr=pr)
    target = out / "summary.json"
    if target.exists():
        _check(target.read_bytes() == _json(report), "unexpected earlier summary")
    else:
        atlas._save(target, report)
    return report


def timings(folder=atlas.ROOT):
    return {host: _session(folder, folder / host, pr=host == HOSTS[0]) for host in HOSTS}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    commands = p.add_subparsers(dest="mode", required=True)
    live = commands.add_parser("measure")
    for option in ("before", "folder", "corpus", "out"):
        live.add_argument("--" + option, type=Path, required=True)
    live.add_argument("--pr", action="store_true", help="include the single shared PR trial")
    offline = commands.add_parser("check")
    offline.add_argument("--folder", type=Path, default=atlas.ROOT)
    args = p.parse_args(argv)
    if args.mode == "measure":
        measure(args.folder, args.out, args.before, args.corpus, pr=args.pr)
    else:
        reports = timings(args.folder)
        _check((args.folder / "timings.json").read_bytes() == _json(reports), "changed timing summary")
        print("verified", len(reports), "hosts")


if __name__ == "__main__":
    main()
