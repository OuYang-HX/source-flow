"""Recount or collect release-wide paired timings for explicit text and call questions."""
import argparse
import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from . import atlas, atlas_cost, benchmark, branch_probe, paired_study as study, scaling
from .palette_study import HOSTS
from .replay import _check, _json, engine_digest

SHARED = ("patina", "glaze", "varnish")
CURRENT = scaling.HERE.parents[1]


def session(folder, runs, before=None, *, pr=False):
    checks, _ = study.metadata(folder)
    live = before is not None
    if live:
        _check(engine_digest() == checks["engine"], "different engine")
        runs.mkdir(parents=True, exist_ok=True)
    common, options = {}, {}
    with TemporaryDirectory() as tmp:
        raw = Path(tmp) / "trial.json"
        for name in SHARED + study.STUDIES:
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
                probe = study.probe(name)
                jobs, expected, groups = probe.workload(study.load(folder, name, checks))
                if live and not archive.exists():
                    probe.TIMER.measure(raw, jobs)
                    atlas_cost._compress(raw, archive)
                raw.write_bytes(gzip.decompress(archive.read_bytes()))
                record = probe.TIMER.summarize(raw, jobs, expected, checks["engine"], groups)
                options[name] = record
            raw.unlink()
            if live:
                print(name, record["rawSha256"], flush=True)
    result = dict(sameRequests=common, differentOptions=options)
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
