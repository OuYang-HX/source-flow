"""Recompute classroom scores and all paired timings without running Java."""
from __future__ import annotations

from . import branch_probe as store, branch_study, brush_cost as cost, brush_probe as first
from . import ink_probe as second, scaling
from .palette_study import HOSTS
from .replay import _check, _json

ROOT = scaling.HERE / "results" / "brush"
# Measured tree, package tree, LF-normalized module digest, raw answers, scores.
HISTORY = {
    "A": ("40f0646b0eb316b79ea79ffd52cdbc8b3e10912a",
          "e186de647d8f3d04ca6b54fc442f3207d7be7dee",
          "2801c22c1676e13642afc34fceef60ffd5118fda733db3bac782fa543f830ba4",
          "154736389c79230aff9b5b08b5cb8413d9a0a6eb6242fe1d97e60e3a5eb315fc",
          "a7406190b79606bb42120d88b86d811f314555c51469081a5e7c8e18c5b5a7c0"),
    "B": ("b9998551f475bcb6dc3c2e58953da912dae1075b",
          "c9700c0af5243f4b1c6e5c3cd92b68fa95a498e1",
          "e8aa1c5d20e7b6ae68d405b242f6b3cdd4bf0d84a1ab61b0ce99c3dba812587a",
          "121f5461a2893501fc23b2d844f84a8e8ea6315da78c1f75853b6dcd36ad0248",
          "c9828f63b13985ce3ab4e4ff0ba2d4d3193118ab4d0211e51596c3da983e86be"),
}
ENGINE = HISTORY["B"][2]


def raw(folder=ROOT):
    return {key: store.load(folder / key / "answers.json.gz", meta[3]) for key, meta in HISTORY.items()}


def observations(folder=ROOT, *, binary=None, archive=None):
    sets = second.boards()
    data = raw(folder)
    if binary is not None or archive is not None:
        _check(binary is not None and archive is not None, "both locator and archive are required")
        old = first.capture(sets["primary"], binary=binary, archive=archive)
        new = second.capture(sets, binary=binary, archive=archive)
        _check(_json(data) == _json(dict(A=old, B=new)), "changed raw decisions or sites")
    scores = dict(A=first.score(sets["primary"], data["A"]),
                  B=second.score(sets, data["B"], data["A"]))
    for key, score in scores.items():
        path = folder / key / "observations.json"
        _check(scaling.digest(path) == HISTORY[key][4] and _json(score) == path.read_bytes(),
               "changed grade")
    return scores


def timings(folder=ROOT):
    sets = second.boards()
    result = {}
    for key, data in raw(folder).items():
        root = folder / key
        _, _, engine, answers, scores = HISTORY[key]
        extended = key == "B"
        receipt = dict(answers=answers, observations=scores, engine=engine,
                       registration=second.REGISTERED if extended else first.REGISTERED, work={}, counts={})
        hosts = result[key] = {host: {} for host in HOSTS}
        for group in (("primary", "ink", "public") if extended else ("primary", "public")):
            work, expected, groups = second.jobs(sets, data, group)
            public = group == "public"
            receipt["work"][group] = branch_study.WORK[group] if public else cost._digest(work)
            receipt["counts"][group] = {k: len(v) for k, v in groups.items()}
            for host in HOSTS:
                path = root / host / (group + ".json")
                if public:
                    measured = cost.summarize_public(path, expected, engine, groups, integers=extended)
                else:
                    measured = cost.summarize(path, work, expected, engine, groups, integers=extended)
                hosts[host][group] = measured
        _check(_json(receipt) == (root / "checks.json").read_bytes(), "different job inventory")
        for host in HOSTS:
            _check(_json(hosts[host]) == (root / host / "timings.json").read_bytes(), "different timings")
    return result


def incremental(folder=ROOT):
    return scaling.benchmark_times([scaling.read(folder / f"pr-{k}.json") for k in "abcdefgh"])
