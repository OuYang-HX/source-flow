"""Collect or verify the same paired workload matrix for a frozen release."""
import gzip
import json
from tempfile import TemporaryDirectory
from pathlib import Path

from . import atlas, atlas_cost, benchmark, branch_probe, scaling, snapshot_batches
from .replay import _check, _json, engine_digest

CURRENT = scaling.HERE.parents[1]


def session(folder, runs, before=None, *, study, shared, options_for, pr=False):
    checks, _ = study.metadata(folder)
    live = before is not None
    if live:
        _check(engine_digest() == checks["engine"], "different engine")
        runs.mkdir(parents=True, exist_ok=True)
    common, options = {}, {}
    with TemporaryDirectory() as tmp:
        raw = Path(tmp) / "trial.json"
        for name in shared + study.probe.SCENARIOS:
            archive = runs / (name + ".json.gz")
            if name in shared:
                timer = atlas_cost._shared(name)
                if live and not archive.exists():
                    timer.measure(raw, before, CURRENT)
                    atlas_cost._compress(raw, archive)
                raw.write_bytes(gzip.decompress(archive.read_bytes()))
                record = timer.summarize(raw, study.PREVIOUS, checks["engine"])
                common[name] = record
            else:
                timer, jobs, expected, groups = options_for(folder, name, checks)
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
