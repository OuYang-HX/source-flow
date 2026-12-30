"""Rebuild all prior and current PR comparisons from immutable classroom inputs."""
from __future__ import annotations

import gzip
import json
import lzma
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory

from . import isolation_cost as cost, isolation_panels as panel, palette_study as previous, scaling
from .branch_cost import _check, _digest
from .replay import _json

ROOT = previous.ROOT.parent / "isolation"
HISTORY = {
    "A": ("794a404d0cf6033afd6f57a2b9062789bb7b8452", "fdaa8e40748a0471157e2e543dd2961f5d8221ed",
          "a321d8d5505fb20548064f2dde13a70240d9fa1432642acb39a98259c9256522"),
    "B": ("bac48e13b59dfd7afc354616c18d922b3d699ffb", "7e9035469df58219abf2cde3286bf7af032b80ed",
          "a0df5abfa2c7675b39a612c30fdd63097faf9e88d2b7b425cd15c30c66b2ebf4"),
    "C": ("75a85e4937576b224b114ebc51ed7006321a3ee1", "7636947b027082b52c3c75ea0860f8f9cd88dd1d",
          "9931216e7133275f82ce396dd23ecf5ce68b01c5c1fa489d85ec81875e75d7c4"),
    "D": ("69d5f0104aae7c2701e389a9eb305ec79a249da3", "dd499f6d58ac4d3ed8a9f9045f64ef48eb941e0c",
          "9e4ed5800ae1ded99c212a1b16681e72691be984398c8febc91f90db412fb44d"),
}
ENGINE = HISTORY["D"][2]
PANEL = "2efef2e9bd8d7843f24246adf3394be1c214b09629312299b7061ee5d1a224da"
TIMES = "b8bee5da778900e037655fe54d31d2731166ee9d9c2d39a61df245dfa5d31399"
ANSWERS = "45a7e38f2f3866bd58ee48f7395a0f5c4f88ba9b01a877f19faf0f6f58ec9332"
WORK = "ccdff485c328385c114c640f759671c7d281f9596e4f4271817ce0c54d9b55c8"


def raw(folder=ROOT):
    payload = gzip.decompress((folder / "answers.json.gz").read_bytes())
    result = json.loads(payload)
    _check(payload == _json(result) and _digest(result) == PANEL, "changed PR answers")
    return result


def observations(folder=ROOT, *, rerun=False):
    packet = raw(folder)
    if rerun:
        from evaluation.cwe.replay import engine_digest
        actual = panel.run(Path(__file__).resolve().parents[2])
        _check(_json(actual) == _json(dict(packet["new"], engine=engine_digest())), "changed live review")
    compared = panel.compare(**packet, engines=dict(old=previous.ENGINE, new=ENGINE))
    _check(_json(compared) == (folder / "observations.json").read_bytes(), "changed PR outcome")
    return compared


def _totals(packet, work):
    """Sum the three observations within each pair before computing percentiles."""
    result = {}
    for job in work:
        if job["mode"] != "reports":
            continue
        key = job["id"]
        ns = {"old": [], "new": []}
        for trial in packet["trials"]:
            index = next(i for i, hit in enumerate(trial["answers"]) if hit[0] == key)
            ns[trial["arm"]].append(sum(trial["ns"][index]))
        old, new = ns["old"], ns["new"]
        result[key] = dict(oldMedianNs=median(old), newMedianNs=median(new),
                           oldP95Ns=sorted(old)[22], newP95Ns=sorted(new)[22],
                           ratio=median(b/a for a, b in zip(old, new, strict=True)))
    return result


def timings(folder=ROOT):
    _check(scaling.digest(folder / "timings.json") == TIMES, "changed measurements")
    base = raw(folder)
    work = cost.jobs()[0]
    _check(_digest(work) == WORK, "changed workload")
    result = {}
    with TemporaryDirectory() as scratch:
        for lane, (tree, code, engine) in HISTORY.items():
            engines = dict(old=previous.ENGINE, new=engine)
            packet = dict(base, new=dict(base["new"], engine=engine))
            check = dict(engines=engines, comparison=_digest(panel.compare(**packet, engines=engines)),
                         samples=_digest(packet), work=WORK, answers=ANSWERS)
            if lane == "D":
                _check(_json(check) == (folder / "checks.json").read_bytes(), "changed final checks")
            hosts = {}
            for host in previous.HOSTS:
                path = Path(scratch) / (lane + "-" + host + ".json")
                path.write_bytes(lzma.decompress((folder / lane / (host + ".json.xz")).read_bytes()))
                summary = cost.summarize(path, previous.ENGINE, engine)
                _check(summary["answers"] == ANSWERS and summary["work"] == WORK, "changed answers or jobs")
                hosts[host] = dict(**summary, totals=_totals(scaling.read(path), work))
            result[lane] = dict(tree=tree, engineTree=code, engine=engine, hosts=hosts, observations=check)
    _check(_json(result) == (folder / "timings.json").read_bytes(), "different paired timings")
    return result


def incremental(folder=ROOT):
    return {lane: scaling.benchmark_times([scaling.read(folder / lane / f"pr-{k}.json") for k in "abcdefgh"])
            for lane in HISTORY}


def memory(folder=ROOT):
    from . import isolation_memory
    expected = {"distinct/512": "1dd1c3f09beb418eacf9b87113066be3b7e79233eb0e5fb3e45441b9bc8b8cd8",
                "repeated/512": "832bb63b25d0f8a75ba8b5a7713d1b464ab3502ba49f926bf107c62f3f9ffad4"}
    # Tie the expected outputs back to the retained, timed comparisons.
    answers = json.loads(lzma.decompress((folder / "D" / "linux-a.json.xz").read_bytes()))
    for trial in answers["trials"]:
        observed = {k: v for k, v in trial["answers"] if k in expected}
        _check(observed == expected, "wrong allocation workload")
    return {host: isolation_memory.summarize(folder / f"memory-{host}.json",
                                              previous.ENGINE, ENGINE, expected)
            for host in previous.HOSTS}
