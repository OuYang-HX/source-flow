"""Recompute classroom report equivalence, pages and paired costs."""
from __future__ import annotations

from . import pending_panels, pending_cost as cost, scaling
from .palette_study import HOSTS
from .replay import _check, _json

ROOT = scaling.HERE / "results" / "pending"
ENGINE = "2be7916e1145bd17ceae1c67ee0aac8a6ab0aae7933cfec7f735923b9444bccd"
PANEL = "8bc40ac17644981c079bfce2b13753f04912128b4180e2e0fbd2df5e34151df2"
WORK = "ae676e6cfe9f6353f019cca6f744a7249a705fea908173b14549a3d506972922"
TIMES = "0a3336f6a6f230e1497390c9cf7387416350317e4465751dbaa0ddb22699fb5d"


def observations(folder=ROOT, *, rerun=False):
    path = folder / "panels.json"
    _check(scaling.digest(path) == PANEL, "changed pending panel")
    expected = scaling.read(path)
    if rerun:
        pending_panels.verify(expected)
    return expected


def timings(folder=ROOT):
    path = folder / "timings.json"
    _check(scaling.digest(path) == TIMES and cost._digest(cost._jobs()) == WORK,
           "changed timing summary or jobs")
    signatures = None
    results = {}
    for host in HOSTS:
        raw = folder / (host + ".json")
        totals = cost.summarize(raw, ENGINE)
        trials = scaling.read(raw)["trials"]
        answers = {(row["id"], row["pending"]): (row["answer"], row["report"]) for row in trials}
        if signatures is None:
            signatures = answers
        _check(len(answers) == 12 and answers == signatures, "different reports or pages")
        results[host] = totals
    _check(_json(results) == path.read_bytes(), "different summary")
    return results


def incremental(folder=ROOT):
    return scaling.benchmark_times([scaling.read(folder / f"pr-{k}.json") for k in "abcdefgh"])
