"""Recount registered axis exercises, validating both choices and all paired costs."""
from __future__ import annotations

import gzip
from pathlib import Path
from tempfile import TemporaryDirectory

from . import branch_probe, axis_probe as study
from .palette_study import HOSTS
from .replay import _check, _json
from .scaling import digest, read
from .axis_probe import ROOT, cost

ENGINE = "189c2306a378c2ef0b81a9d8ae33b517ee0a76da0ecdac2af7c481a79ffc009b"
PRIOR = "59c0535373c90a213000edad8d15ca4c1851cde53150bc32eba854d786bebca4"
RAW = "52837b92f630d58341ad48faab1b81ff777daf42aee09cbce0c0c68f96dbdca3"
LEGACY = "cdd7207a06a3eedfb3eb76996255bf610093ce6f0b343b1ab4d97523b9cf00f4"
SCORES = "6d2eba6d95d39135b92a675ac9ac166378fc1bd4ea92f432957a4c90d52f7d72"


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
    _check((len(jobs), len(groups["regular"]), len(groups["protection"])) == (280, 240, 40),
           "different workload")
    reports = {}
    with TemporaryDirectory() as scratch:
        for host in HOSTS:
            path = Path(scratch) / (host + ".json")
            path.write_bytes(gzip.decompress((folder / (host + ".json.gz")).read_bytes()))
            reports[host] = study.TIMER.summarize(path, jobs, expected, ENGINE, groups)
    return reports
