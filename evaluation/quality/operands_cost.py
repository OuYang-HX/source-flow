"""Grouped comparison of shared workloads, arithmetic, aliases and Boolean PRs."""
import argparse
import gzip
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from jstring.review import review
from . import (atlas, atlas_cost, fact_cost, operands_probe as probe,
               operands_study as study, scaling, swatches_probe)
from .palette_study import HOSTS
from .replay import _check, _json, engine_digest

SHARED = ("patina", "glaze", "varnish")
CURRENT = scaling.HERE.parents[1]


class Layers(swatches_probe._Timer):
    def header(self, jobs, engine):
        return dict(super().header(jobs, engine), protocol="boolean-input-alignment-v1")

    def trial(self, jobs, arm, engine):
        cold, repeat, values = [], [], []
        for job in jobs:
            args = dict(probe.arguments(job), align_boolean_inputs=arm == "after")
            start = perf_counter_ns()
            full = review(**args)
            cold.append(perf_counter_ns() - start)
            start = perf_counter_ns()
            pending = review(**args, pending_only=True)
            repeat.append(perf_counter_ns() - start)
            _check(pending == dict(full, pendingOnly=True, items=[i for i in full["items"] if i["needsReview"]]),
                   "inconsistent Boolean review")
            values.append([job["id"], dict(sha256=fact_cost._digest(full))])
        return dict(cold=cold, repeat=repeat, answersSha256=fact_cost._digest(values), engineSha256=engine), values


def _options(folder, name, checks):
    jobs, expected, groups = probe.workload(name, study.load(folder, name, checks))
    if name == "layer":
        for rows in expected.values():
            for key, reply in rows.items():
                rows[key] = dict(sha256=fact_cost._digest(reply))
        return Layers("review", dict(align=False), dict(align=True)), jobs, expected, groups
    return fact_cost.Comparison(probe.earlier.FACT, *probe.OPTIONS[name]), jobs, expected, groups


def session(folder, runs, before=None):
    checks, _ = study.metadata(folder)
    engine = checks["engine"]
    if before is not None:
        _check(engine_digest() == engine, "different engine")
        runs.mkdir(parents=True, exist_ok=True)
    common, options = {}, {}
    with TemporaryDirectory() as tmp:
        raw = Path(tmp) / "trial.json"
        for name in SHARED + probe.SCENARIOS:
            archive = runs / (name + ".json.gz")
            if name in SHARED:
                timer = atlas_cost._shared(name)
                observe = (before, CURRENT)
                replay = (study.PREVIOUS, engine)
            else:
                timer, jobs, answers, groups = _options(folder, name, checks)
                observe = (jobs,)
                replay = (jobs, answers, engine, groups)
            if before is not None and not archive.exists():
                timer.measure(raw, *observe)
                atlas_cost._compress(raw, archive)
            raw.write_bytes(gzip.decompress(archive.read_bytes()))
            entry = timer.summarize(raw, *replay)
            (common if name in SHARED else options)[name] = entry
            raw.unlink()
            if before is not None:
                print(name, entry["rawSha256"], flush=True)
    result = dict(sameRequests=common, differentOptions=options)
    if before is not None:
        _check(engine_digest() == engine, "engine changed during timing")
        target = runs / "summary.json"
        if not target.exists():
            atlas._save(target, result)
        _check(target.read_bytes() == _json(result), "different saved measurement")
    return result


def timings(folder=study.ROOT):
    return {h: session(folder, folder / h) for h in HOSTS}


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    modes = cli.add_subparsers(dest="mode", required=True)
    live = modes.add_parser("measure")
    for option in ("before", "folder", "out"):
        live.add_argument("--" + option, type=Path, required=True)
    modes.add_parser("check").add_argument("--folder", type=Path, default=study.ROOT)
    args = cli.parse_args(argv)
    if args.mode == "measure":
        session(args.folder, args.out, args.before)
    else:
        _check((args.folder / "timings.json").read_bytes() == _json(timings(args.folder)),
               "changed measurement summary")
        print("verified", len(HOSTS), "hosts")


if __name__ == "__main__":
    main()
