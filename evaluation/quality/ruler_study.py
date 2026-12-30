"""Recount registered ruler exercises, validating both choices and all paired costs."""
from __future__ import annotations

import gzip
from pathlib import Path
from tempfile import TemporaryDirectory

from . import branch_probe, ruler_probe as study
from .palette_study import HOSTS
from .replay import _check, _json
from .scaling import digest, read
from .ruler_probe import ROOT, cost

ENGINE = "29292315228319c827dede42f43d62000562fbea7487674975c255032a278eb6"
PRIOR = "a6e8bff9216589b8d543d76bca5356c44620feb89d253c55dafdd39d905b7946"
RAW = "7362294cd637719c175753eacbedc1fd397e2b15624ca3ca6f35983093191059"
LEGACY = "03a6f1bf04ddac662bb8e3d11ac2801d33c897f089b398d34cd0dc07797897a6"
SCORES = "dc0988e4e422d2be9264448fc197db8ace95f249a0e133a4e158557c9062da83"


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
    _check(sum(map(len, groups.values())) == len(jobs) == read(folder / "observations.json")["targets"],
           "different workload")
    reports = {}
    with TemporaryDirectory() as scratch:
        for host in HOSTS:
            path = Path(scratch) / (host + ".json")
            path.write_bytes(gzip.decompress((folder / (host + ".json.gz")).read_bytes()))
            reports[host] = study.TIMER.summarize(path, jobs, expected, ENGINE, groups)
    return reports
