"""Recount registered umber exercises, validating both choices and all paired costs."""
from __future__ import annotations

import gzip
from pathlib import Path
from tempfile import TemporaryDirectory

from . import branch_probe, umber_probe as study
from .palette_study import HOSTS
from .replay import _check, _json
from .scaling import digest, read
from .umber_probe import ROOT, cost

ENGINE = "3efc23609d0619a909bd364075358dfa7872623fa6fd91be9f5a41acff350296"
PRIOR = "a1f4c8a37a23ba067a6dce67076da51478292371a9eb12e8d7cbde07fac4d655"
RAW = "e0dec51abf26d6ac9a698a227e4e49ce53be3f46a63a067ac8159a22d3e10f99"
LEGACY = "ce5783cde2c6f986b13445c73868c9b0b8f08fa2a28fa4e507a928fe65cf8f3c"
SCORES = "d300aee44493bb34492eb9328bfbbecd057a05aca698acbe75e39e9fecedbc78"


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
    _check((len(groups["primary"]), len(groups["public"])) == (120, 98), "different sets")
    _check((len(jobs), len(groups["regular"]), len(groups["protection"])) == (218, 96, 24),
           "different workload")
    reports = {}
    with TemporaryDirectory() as scratch:
        for host in HOSTS:
            path = Path(scratch) / (host + ".json")
            path.write_bytes(gzip.decompress((folder / (host + ".json.gz")).read_bytes()))
            reports[host] = study.TIMER.summarize(path, jobs, expected, ENGINE, groups)
    return reports
