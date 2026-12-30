"""Recount registered pigment exercises, validating both choices and all paired costs."""
from __future__ import annotations

import gzip
from pathlib import Path
from tempfile import TemporaryDirectory

from . import branch_probe, pigment_probe as study
from .palette_study import HOSTS
from .replay import _check, _json
from .scaling import digest, read
from .pigment_probe import ROOT, cost

ENGINE = "4e312ef830e15bf121b15d4cbddf23680ff6041334cbb6dc7995a09703363401"
PRIOR = "05a39a47e4d1c1f16eaa237d957e5d42ce09a077468c6d85d856ca8093fb5b01"
RAW = "f13c33c3e6c04a4f37268939a60f650b411ba743a45d8eb9b12291a893879c61"
LEGACY = "a890efbe9bacdfbe5738a9187b8d6bb182c5b138f5694ab1b9955c860cb2125c"
SCORES = "0af39a92becf21a49f48a23a0874d173b9ff4afe2b8f13e4aa89116fe8e520be"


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
    _check((len(groups["primary"]), len(groups["public"])) == (112, 98), "different sets")
    _check((len(jobs), len(groups["regular"]), len(groups["protection"])) == (210, 96, 16),
           "different workload")
    reports = {}
    with TemporaryDirectory() as scratch:
        for host in HOSTS:
            path = Path(scratch) / (host + ".json")
            path.write_bytes(gzip.decompress((folder / (host + ".json.gz")).read_bytes()))
            reports[host] = cost.summarize(path, jobs, expected, ENGINE, groups)
    return reports
