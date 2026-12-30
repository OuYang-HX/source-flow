"""One batch for shared requests, opt-in analysis and scan receipt overhead."""
import argparse
import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from jstring import Inspector, Request
from jstring.review import review
from . import (atlas, atlas_cost, branch_probe, fact_cost, fresco_probe as probe,
               fresco_study as study, receipt_cost, scaling, swatches_probe)
from .palette_study import HOSTS
from .replay import _check, _json, engine_digest

SHARED = ("patina", "glaze", "varnish")
CURRENT = scaling.HERE.parents[1]


class Columns(swatches_probe._Timer):
    def header(self, jobs, engine):
        return dict(super().header(jobs, engine), protocol="single-result-column-v1")

    def trial(self, jobs, arm, engine):
        cold, repeat, values = [], [], []
        for job in jobs:
            args = dict(probe.earlier.arguments(job), pair_by_context=True, explain_differences=True,
                        contract=self.before if arm == "before" else self.after)
            start = perf_counter_ns()
            full = review(**args)
            cold.append(perf_counter_ns() - start)
            start = perf_counter_ns()
            pending = review(**args, pending_only=True)
            repeat.append(perf_counter_ns() - start)
            _check(pending == dict(full, pendingOnly=True, items=[i for i in full["items"] if i["needsReview"]]),
                   "inconsistent SQL review")
            values.append([job["id"], dict(sha256=fact_cost._digest(full))])
        return dict(cold=cold, repeat=repeat, answersSha256=fact_cost._digest(values), engineSha256=engine), values


class Inputs(fact_cost.Comparison):
    def header(self, jobs, engine):
        projected = [{k: v for k, v in j.items() if k != "options"} for j in jobs]
        return dict(super().header(projected, engine), jobsSha256=fact_cost._digest(jobs),
                    protocol="manual-and-derived-boolean-inputs-v1")

    def trial(self, jobs, arm, engine):
        cold, repeat, values = [], [], []
        for job in jobs:
            path = job["file"]
            request = Request(path, job["start"], job["end"], self.fact, job["options"][arm])
            files = {path: job["source"]}
            start = perf_counter_ns()
            view = Inspector(files)
            first = view.decide(request)
            cold.append(perf_counter_ns() - start)
            start = perf_counter_ns()
            second = view.decide(request)
            repeat.append(perf_counter_ns() - start)
            _check(first == second, "different repeated Boolean decision")
            values.append([job["id"], first.to_dict()])
            del view, first, second
        return dict(cold=cold, repeat=repeat, answersSha256=fact_cost._digest(values), engineSha256=engine), values


def _options(folder, name, checks):
    jobs, expected, groups = probe.workload(name, study.load(folder, name, checks))
    if name == "paint_columns":
        for rows in expected.values():
            for key, reply in rows.items():
                rows[key] = dict(sha256=fact_cost._digest(reply))
        return Columns("review", probe.SQL, probe.COLUMN), jobs, expected, groups
    if name == "toggle":
        return Inputs(probe.FACT, dict(binding="manual"), dict(binding="derived")), jobs, expected, groups
    _check(name == "stencil", "unknown comparison")
    return fact_cost.Comparison(probe.earlier.FACT, probe.last.NAMED, probe.SCALAR), jobs, expected, groups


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
    scan = runs / "receipt.json.gz"
    if before is not None and not scan.exists():
        branch_probe.save(scan, receipt_cost.measure(engine))
    data = json.loads(gzip.decompress(scan.read_bytes()))
    result = dict(sameRequests=common, differentOptions=options, receipt=receipt_cost.summary(data, engine))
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
