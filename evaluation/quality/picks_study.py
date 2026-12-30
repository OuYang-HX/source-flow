"""Recount registered picks exercises, validating both choices and all paired costs."""
from __future__ import annotations

import gzip
from pathlib import Path
from tempfile import TemporaryDirectory

from . import branch_probe, picks_probe as study
from .palette_study import HOSTS
from .replay import _check, _json
from .scaling import digest, read
from .picks_probe import ROOT, cost

ENGINE = "dfbdc1b42030d6a173b1c647611a747c65b0ca8c139667d0c1c5f58352f4cf11"
PRIOR = "3965232f72be8d81575beb1d3a11859f90b59c7aed0d9833c70aaf8111ec3888"
RAW = "a14ee5eb546deaf2403e6e6d443566203463a54d40ca6cb43e45229cd99598e5"
LEGACY = "30ec2b785ad63a834003fd6e5c296a76e9f75cb6fb2dad5f76a06e2e5448d9c2"
SCORES = "78534cf8e9c285833198c39aeee285ca6025d629fe67a7ea668a84d405f3d9e7"


def raw(folder=ROOT):
    return branch_probe.load(folder / "answers.json.gz", RAW)


def observations(folder=ROOT, *, binary=None):
    packet = raw(folder)
    old = branch_probe.load(folder / "legacy.json.gz", LEGACY)
    _check(_json(study.legacy(packet)) == _json(old), "different baseline")
    if binary is not None:
        _check(_json(study.capture(binary)) == _json(packet), "different replay")
    report = study.score(packet)
    path = folder / "observations.json"
    _check(digest(path) == SCORES and path.read_bytes() == _json(report), "different answers")
    return report


def timings(folder=ROOT):
    jobs, expected, groups = study.workload(raw(folder))
    _check((len(jobs), len(groups["regular"]), len(groups["protection"])) == (240, 216, 24),
           "different workload")
    reports = {}
    with TemporaryDirectory() as scratch:
        for host in HOSTS:
            path = Path(scratch) / (host + ".json")
            path.write_bytes(gzip.decompress((folder / (host + ".json.gz")).read_bytes()))
            reports[host] = study.TIMER.summarize(path, jobs, expected, ENGINE, groups)
    return reports
