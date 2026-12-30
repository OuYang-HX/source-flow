"""Measure paired edit, named operand, component witness and Git costs together."""
import argparse
from pathlib import Path
from time import perf_counter_ns

from jstring import Inspector
from jstring.architecture import Architecture
from jstring.review import review
from . import chapter_probe, easel_probe as probe, easel_study as study
from . import fact_cost, group_cost, swatches_probe
from .palette_study import HOSTS
from .replay import _check, _json

SHARED = ("patina", "glaze", "varnish")


class Witnesses(chapter_probe._Timer):
    def header(self, jobs, engine):
        return dict(super().header(jobs, engine), protocol="component-witnesses-v1")

    def trial(self, jobs, arm, engine):
        cold, repeat, values = [], [], []
        for job in jobs:
            question = probe.question(job, arm)
            start = perf_counter_ns()
            scope = Architecture(Inspector(job["sources"]))
            first = chapter_probe._ask(scope, question)
            cold.append(perf_counter_ns() - start)
            start = perf_counter_ns()
            second = chapter_probe._ask(scope, question)
            repeat.append(perf_counter_ns() - start)
            _check(first == second, "different repeated answer")
            values.append([job["id"], first])
            del scope, first, second
        return dict(cold=cold, repeat=repeat, answersSha256=fact_cost._digest(values), engineSha256=engine), values


class Delta(swatches_probe._Timer):
    def header(self, jobs, engine):
        return dict(super().header(jobs, engine), protocol="review-exterior-v1")

    def trial(self, jobs, arm, engine):
        cold, repeat, values = [], [], []
        for job in jobs:
            args = dict(probe.prior.arguments(job), explain_differences=True, pair_by_context=arm == "after")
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
    if name == "surround":
        for records in expected.values():
            for identifier, report in records.items():
                records[identifier] = dict(sha256=fact_cost._digest(report))
        bench = Delta("review", dict(pairByContext=False), dict(pairByContext=True))
    elif name == "canvas":
        bench = Witnesses("architecture", dict(kind=probe.CHECKS["before"]), dict(kind=probe.CHECKS["after"]))
    else:
        _check(name == "border", "unknown time group")
        bench = fact_cost.Comparison(probe.prior.FACT, probe.STRICT, probe.NAMED)
    return bench, jobs, expected, groups


def session(folder, runs, before=None, *, pr=False):
    return group_cost.session(folder, runs, before, study=study, shared=SHARED, options_for=_options, pr=pr)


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
