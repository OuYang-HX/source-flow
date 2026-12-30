"""Recount registered number exercises, validating both choices and all paired costs."""
from __future__ import annotations

import gzip
from pathlib import Path
from tempfile import TemporaryDirectory

from . import branch_probe, brush_cost, number_probe as study
from .palette_study import HOSTS
from .replay import _check, _json
from .scaling import digest, read
from .number_probe import ROOT, cost

ENGINE = "c2fb5c1c5cad19cab7f5ab8456f43e8c0dad8f8b6cc3b170447ce02ead8a7c86"
PRIOR = "4e312ef830e15bf121b15d4cbddf23680ff6041334cbb6dc7995a09703363401"
RAW = "77e02b8fffe7465adff8b1e591cf3a7f5cdc17aac3ba0bb7f07502e95759a788"
LEGACY = "aceb888d45aa137f2a9d87af89ac49fe235ad958d9487f5069f9c8eecd56ddc5"
SCORES = "e84a061a62731da99d92ba927ec51312926a9895eb64f029462e842c1e50e746"


def raw(folder=ROOT):
    return branch_probe.load(folder / "answers.json.gz", RAW)


def observations(folder=ROOT, *, binary=None, archive=None):
    packet = raw(folder)
    old = branch_probe.load(folder / "legacy.json.gz", LEGACY)
    _check(_json(study.legacy(packet)) == _json(old), "different baseline")
    if binary is not None:
        _check(archive is not None, "Test262 text directory required for fresh replay")
        _check(_json(study.capture(binary, archive)) == _json(packet), "different replay")
    report = study.score(packet)
    path = folder / "observations.json"
    _check(digest(path) == SCORES and path.read_bytes() == _json(report), "different answers")
    return report


def timings(folder=ROOT):
    """Validate the timing schedule using pinned source hashes, without shipping the JS."""
    packet = raw(folder)
    jobs, expected, groups = study.workload(packet)
    metadata = read(folder / "checks.json")
    _check(metadata["engine"] == ENGINE and metadata["raw"] == RAW and
           metadata["observations"] == SCORES and metadata["legacy"] == LEGACY, "different study")
    _check(jobs and len(jobs) == sum(map(len, groups.values()))
           and cost._digest(jobs) == metadata["jobs"]
           and cost._digest(expected) == metadata["expected"]
           and cost._digest(groups) == metadata["groups"], "different request population")
    reports = {}
    with TemporaryDirectory() as scratch:
        for host in HOSTS:
            path = Path(scratch) / (host + ".json")
            path.write_bytes(gzip.decompress((folder / (host + ".json.gz")).read_bytes()))
            header = dict(version=1, pairs=24, engineSha256=ENGINE, jobsSha256=metadata["fullJobs"],
                          protocol="single-source-fact-v1", fact=study.TIMER.fact,
                          contracts=dict(before=study.OLD, after=study.NEW), answersSha256={})
            reports[host] = brush_cost._summarize(path, jobs, expected, groups, header)
    return reports
