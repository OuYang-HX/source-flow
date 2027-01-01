"""Compare the complete old answers and the name-filtered search on a frozen panel."""
from __future__ import annotations

import argparse
from copy import deepcopy
from pathlib import Path

from jstring import Request
from . import atlas, branch_probe, name_cost, operands_study as prior, palette_probe, rolling
from .replay import _check, _json, engine_digest
from .scaling import HERE, read

ROOT = HERE / "results" / "canopy"
BASELINE = "a55fc5bb6802d2f6e96418db97e882e5fb2c3555cca8b9f504286aa951025395"
HOSTS = ("linux-a", "windows")
SEARCH = ("motif", "charcoal", "stencil", "border")
FACT = "argument_sources"


def _previous():
    checks = prior.metadata()[0]
    _check(checks["engine"] == BASELINE, "unexpected previous edition")
    return checks


def _observe(panel, c):
    item = prior.probe.job(panel, c)
    selection = prior.probe.OPTIONS["motif" if panel == "motif" else "charcoal"][1]
    requests = [Request(item["file"], item["start"], item["end"], FACT, contract)
                for contract in (selection, dict(selection, callerIndex="by-name"))]
    return palette_probe._execute(item, requests)


def capture(folder: Path, binary: Path):
    """Revisit earlier exercises only. No new held-out or CWE claims."""
    folder.mkdir(parents=True)
    engine, checks = engine_digest(), _previous()
    history, packets = {}, {}
    for name in prior.SETS:
        existing = prior.probe.capture(name, binary)
        sample = dict(raw=atlas._hash(existing), scores=atlas._hash(prior.probe.score(name, existing)))
        _check(all(checks["studies"][name][k] == v for k, v in sample.items()),
               "different original answer or grade in " + name)
        history[name] = sample
        if name not in SEARCH:
            continue
        observed = {c["id"]: _observe(name, c) for c in prior.probe.boards(name)
                    if c["id"] in existing["answers"]}
        packets[name] = branch_probe.save(folder / (name + ".json.gz"), observed)
    _check(engine_digest() == engine, "changed engine during capture")
    atlas._save(folder / "checks.json", dict(engine=engine, baseline=BASELINE, history=history, raw=packets))
    atlas._save(folder / "scores.json", observations(folder))


def _comparable(value, *, named):
    copy = deepcopy(value)
    g = copy["answer"]["facts"][FACT]
    counters = None
    if named:
        _check(g.pop("callerIndex") == "by-name" and g["unresolvedSites"] is None,
               "expected a name-directed observation")
        counters = g.pop("callerSearch")
        total = counters["sites"]
        _check(set(counters) == {"candidates", "sites", "names"}
               and type(counters["names"]) is int and 0 <= counters["names"] <= 32
               and type(counters["candidates"]) is int
               and (total is None or type(total) is int and 0 <= total <= 32768)
               and 0 <= counters["candidates"] <= min(total or 0, 4096), "invalid work counters")
        if not g["indexUsed"]:
            _check(counters == dict(candidates=0, names=0, sites=None), "unrequested index")
    g.pop("unresolvedSites")
    return copy, counters


def observations(folder=ROOT):
    previous, checks = _previous(), read(folder / "checks.json")
    history = {name: {k: part[k] for k in ("raw", "scores")} for name, part in previous["studies"].items()}
    _check(checks["baseline"] == BASELINE and checks["history"] == history and set(checks["raw"]) == set(SEARCH),
           "different originals")
    reports = {}
    for name in SEARCH:
        pairs = branch_probe.load(folder / (name + ".json.gz"), checks["raw"][name])
        old = prior.load(prior.ROOT, name, previous)
        _check(pairs.keys() == old["answers"].keys(), "incomplete queries")
        scores = prior.probe.score(name, dict(anchors=old["anchors"], answers=pairs))
        differences = []
        sites = candidates = used = 0
        for key, (baseline, named) in pairs.items():
            _check(_json(baseline) == _json(old["answers"][key][1]), "different previous decision")
            first, _ = _comparable(baseline, named=False)
            second, counts = _comparable(named, named=True)
            if _json(first) != _json(second):
                differences.append(key)
            sites += counts["sites"] or 0
            candidates += counts["candidates"]
            used += counts["sites"] is not None
        reports[name] = dict(total=scores["total"], splits=scores["splits"], positions=scores["positions"],
                             targets=scores["targets"], differences=sorted(differences), used=used,
                             sites=sites, candidates=candidates)
    return reports


def measurement(output):
    return dict(rolling=rolling.summary(output / "rolling"), names=name_cost.summary(output / "names"))


def verify(folder=ROOT):
    _check(_json(observations(folder)) == (folder / "scores.json").read_bytes(), "changed scores")
    measurements = {host: measurement(folder / host) for host in HOSTS}
    _check(_json(measurements) == (folder / "timings.json").read_bytes(), "changed measurements")
    return measurements


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="mode", required=True)
    live = commands.add_parser("capture")
    live.add_argument("--binary", type=Path, required=True)
    live.add_argument("--out", type=Path, required=True)
    commands.add_parser("check").add_argument("--folder", type=Path, default=ROOT)
    for name in ("rolling", "names"):
        commands.add_parser(name).add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.mode == "capture":
        capture(args.out, args.binary)
    elif args.mode == "check":
        print("verified", len(verify(args.folder)), "hosts")
    else:
        (rolling if args.mode == "rolling" else name_cost).session(args.out)


if __name__ == "__main__":
    main()
