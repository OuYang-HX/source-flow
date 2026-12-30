"""Recount or collect the grouped PR, caller, CLI and Git reader comparison."""
import argparse
import gzip
import json
from pathlib import Path
from time import perf_counter_ns
from tempfile import TemporaryDirectory

from jstring.review import review
from . import atlas, atlas_cost, benchmark, branch_probe, fact_cost, scaling, snapshot_batches
from . import swatches_probe, trellis_probe as probe, trellis_study as study
from .palette_study import HOSTS
from .replay import _check, _json, engine_digest

SHARED = ("patina", "glaze", "line", "varnish")
CURRENT = scaling.HERE.parents[1]


class Delta(swatches_probe._Timer):
    def header(self, jobs, engine):
        return dict(super().header(jobs, engine), protocol="review-difference-v1")

    def trial(self, jobs, arm, engine):
        cold, repeat, values = [], [], []
        for job in jobs:
            args = dict(probe.arguments(job), explain_differences=arm == "after")
            start = perf_counter_ns()
            full = review(**args)
            cold.append(perf_counter_ns() - start)
            start = perf_counter_ns()
            brief = review(**args, pending_only=True)
            repeat.append(perf_counter_ns() - start)
            _check(brief == dict(full, pendingOnly=True, items=[i for i in full["items"] if i["needsReview"]]),
                   "inconsistent pending report")
            values.append([job["id"], dict(sha256=fact_cost._digest(full))])
        return dict(cold=cold, repeat=repeat, answersSha256=fact_cost._digest(values), engineSha256=engine), values


def _options(folder, name, checks):
    jobs, expected, groups = probe.workload(name, study.load(folder, name, checks))
    if name == "frieze":
        for records in expected.values():
            for identifier, report in records.items():
                records[identifier] = dict(sha256=fact_cost._digest(report))
        bench = Delta("review", dict(explainDifferences=False), dict(explainDifferences=True))
    else:
        bench = fact_cost.Comparison(probe.FACT, probe.LOCAL, probe.OPTIONS[name])
    return bench, jobs, expected, groups


def session(folder, runs, before=None, *, pr=False):
    checks, _ = study.metadata(folder)
    live = before is not None
    if live:
        _check(engine_digest() == checks["engine"], "different engine")
        runs.mkdir(parents=True, exist_ok=True)
    common, options = {}, {}
    with TemporaryDirectory() as tmp:
        raw = Path(tmp) / "trial.json"
        for name in SHARED + probe.SCENARIOS:
            archive = runs / (name + ".json.gz")
            if name in SHARED:
                timer = atlas_cost._shared(name)
                if live and not archive.exists():
                    timer.measure(raw, before, CURRENT)
                    atlas_cost._compress(raw, archive)
                raw.write_bytes(gzip.decompress(archive.read_bytes()))
                record = timer.summarize(raw, study.PREVIOUS, checks["engine"])
                common[name] = record
            else:
                timer, jobs, expected, groups = _options(folder, name, checks)
                if live and not archive.exists():
                    timer.measure(raw, jobs)
                    atlas_cost._compress(raw, archive)
                raw.write_bytes(gzip.decompress(archive.read_bytes()))
                record = timer.summarize(raw, jobs, expected, checks["engine"], groups)
                options[name] = record
            raw.unlink()
            if live:
                print(name, record["rawSha256"], flush=True)
    batch = runs / "git.json.gz"
    if live and not batch.exists():
        branch_probe.save(batch, snapshot_batches.measure(before, CURRENT))
    payload = json.loads(gzip.decompress(batch.read_bytes()))
    if live:
        _check(payload["readers"] == {k: scaling.digest(v / "jstring/git_snapshot.py")
                                      for k, v in (("before", before), ("after", CURRENT))}, "different Git reader")
    result = dict(sameRequests=common, differentOptions=options,
                  git=dict(readers=payload["readers"], samples=snapshot_batches.summary(payload)))
    if pr:
        saved = runs / "pr.json.gz"
        if live and not saved.exists():
            branch_probe.save(saved, [benchmark.compare(before, CURRENT) for _ in range(8)])
        result["pr"] = scaling.benchmark_times(json.loads(gzip.decompress(saved.read_bytes())))
    if live:
        _check(engine_digest() == checks["engine"], "engine changed during timing")
        target = runs / "summary.json"
        if not target.exists():
            atlas._save(target, result)
        _check(target.read_bytes() == _json(result), "different saved measurement")
    return result


def timings(folder=study.ROOT):
    return {host: session(folder, folder / host, pr=host == HOSTS[0]) for host in HOSTS}


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    modes = cli.add_subparsers(dest="mode", required=True)
    live = modes.add_parser("measure")
    for option in ("before", "folder", "out"):
        live.add_argument("--" + option, type=Path, required=True)
    live.add_argument("--pr", action="store_true")
    modes.add_parser("check").add_argument("--folder", type=Path, default=study.ROOT)
    args = cli.parse_args(argv)
    if args.mode == "measure":
        session(args.folder, args.out, args.before, pr=args.pr)
    else:
        _check((args.folder / "timings.json").read_bytes() == _json(timings(args.folder)),
               "changed measurement summary")
        print("verified", len(HOSTS), "hosts")


if __name__ == "__main__":
    main()
