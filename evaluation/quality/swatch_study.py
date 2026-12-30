"""Recount registered swatch exercises, validating both choices and all paired costs."""
from __future__ import annotations

import gzip
from pathlib import Path
from tempfile import TemporaryDirectory

from . import branch_probe, swatch_probe as study
from .palette_study import HOSTS
from .replay import _check, _json
from .scaling import digest, read
from .swatch_probe import ROOT, cost

ENGINE = "14422f4dd39d522f8f32866abbd780a947a7f1780e0d2a7de509b0dfcfa71851"
PRIOR = "dfbdc1b42030d6a173b1c647611a747c65b0ca8c139667d0c1c5f58352f4cf11"
RAW = "3759ec2f827aaf683a935681ac55fd009c6d44b3d9210397fa2faf0f36d5e4df"
LEGACY = "0a165077f7ae1e0208b7705e090f7996917f396b168e1b9880f396a5b09ad4c5"
SCORES = "68271793e1e610a7b5056e029ea47fda9de4ebfb2769f80879a80220d5ec00d3"


def raw(folder=ROOT):
    return branch_probe.load(folder / "answers.json.gz", RAW)


def observations(folder=ROOT, *, binary=None, archive=None):
    packet = raw(folder)
    old = branch_probe.load(folder / "legacy.json.gz", LEGACY)
    _check(_json(study.legacy(packet)) == _json(old), "different baseline")
    if binary is not None:
        _check(archive is not None, "teaching archive required for a fresh replay")
        _check(_json(study.capture(binary, archive)) == _json(packet), "different replay")
    report = study.score(packet)
    path = folder / "observations.json"
    _check(digest(path) == SCORES and path.read_bytes() == _json(report), "different answers")
    return report


def timings(folder=ROOT):
    jobs, expected, groups = study.workload(raw(folder))
    _check((len(groups["primary"]), len(groups["public"])) == (84, 98), "different sets")
    _check((len(jobs), len(groups["regular"]), len(groups["protection"])) == (182, 72, 12),
           "different workload")
    reports = {}
    with TemporaryDirectory() as scratch:
        for host in HOSTS:
            path = Path(scratch) / (host + ".json")
            path.write_bytes(gzip.decompress((folder / (host + ".json.gz")).read_bytes()))
            reports[host] = cost.summarize(path, jobs, expected, ENGINE, groups)
    return reports


def reads(folder=ROOT):
    from . import swatch_read_cost
    observations = raw(folder)["public"]
    outputs = read(folder / "reads.json")
    _check(set(outputs) == set(HOSTS), "different devices")
    reports = {}
    for host, row in outputs.items():
        result = swatch_read_cost.summarize(row["raw"], observations)
        _check(_json(result) == _json(row["summary"]), "different archive measurements")
        reports[host] = result
    return reports
