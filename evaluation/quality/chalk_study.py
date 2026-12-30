"""Recount registered chalk exercises, validating both choices and all paired costs."""
from __future__ import annotations

import gzip
from pathlib import Path
from tempfile import TemporaryDirectory

from . import branch_probe, chalk_probe as study
from .palette_study import HOSTS
from .replay import _check, _json
from .scaling import digest, read
from .chalk_probe import ROOT, cost

ENGINE = "3965232f72be8d81575beb1d3a11859f90b59c7aed0d9833c70aaf8111ec3888"
PRIOR = "7384d0973ac30fe22c1b152132ab9212db14cfa94ecdb8a1ff63e0149f874247"
RAW = "381c0fbcf12d7e7059d44b9aaa0fbcd69af8703f149d793b9a84efd83e1968c8"
LEGACY = "c8650d0d2f94a332619e87b304102bd841731e968609ce8f7404b0f987c9bce3"
SCORES = "0c96f3c875e1ae6b6bab6eabebae45d417534391939e64087d37283a044235f0"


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
    _check((len(jobs), len(groups["regular"]), len(groups["protection"])) == (104, 96, 8),
           "different workload")
    reports = {}
    with TemporaryDirectory() as scratch:
        for host in HOSTS:
            path = Path(scratch) / (host + ".json")
            path.write_bytes(gzip.decompress((folder / (host + ".json.gz")).read_bytes()))
            reports[host] = cost.summarize(path, jobs, expected, ENGINE, groups)
    return reports
