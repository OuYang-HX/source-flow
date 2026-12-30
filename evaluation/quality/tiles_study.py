"""Recount registered row conditions without modifying the earlier selectors."""
from __future__ import annotations

import gzip
from pathlib import Path
from tempfile import TemporaryDirectory

from . import batches, branch_probe, palette_study as previous, tiles_probe as study
from .palette_study import HOSTS
from .replay import _check, _json, _write
from .scaling import digest, read
from .tiles_probe import ROOT, cost

ENGINE = "7384d0973ac30fe22c1b152132ab9212db14cfa94ecdb8a1ff63e0149f874247"
PRIOR = "2be7916e1145bd17ceae1c67ee0aac8a6ab0aae7933cfec7f735923b9444bccd"
RAW = "59a6fb468612e0191c30ee004add7677fa42d119f5fc7080347a7b66293f04b1"
LEGACY = "3829d790afd85e68fd93358f8c9b71459136586fb9e43153e01bcaf1987fe49a"
SCORES = "8c31ed70cd4a99558b1453ec09db437c7e031fcb52bb1e0481c2f11fe9d77cac"
CELLS = "f590745c22a20546a08c59ffa3deded7b45193045328430517efc3430041f57a"


def raw(folder=ROOT):
    return branch_probe.load(folder / "answers.json.gz", RAW)


def observations(folder=ROOT, *, binary=None, grammars=None):
    packet = raw(folder)
    old = branch_probe.load(folder / "legacy.json.gz", LEGACY)
    _check(_json(study.legacy(packet)) == _json(old), "different baseline")
    if binary is not None:
        _check(_json(study.capture(binary, grammars)) == _json(packet), "different replay")
    report = study.score(packet)
    for key, checksum, value in (("observations", SCORES, report), ("projection", CELLS, study.project(report))):
        path = folder / (key + ".json")
        _check(digest(path) == checksum and path.read_bytes() == _json(value), "different answers")
    return report


def assemble(previous_at_engine, folder, engine=ENGINE):
    result = observations(folder)
    cells = study.project(result)
    extras = read(previous_at_engine / "coverage.json")["classroom"]["supplemental"]
    _check(extras == read(previous.ROOT / "coverage.json")["classroom"]["supplemental"],
           "changed previous supplements")
    for language in study.LANGUAGES:
        previous.rules(previous.ROOT, language)
    panels = dict(registration=study.REGISTERED, answers=RAW, legacy=LEGACY,
                  observations=SCORES, projection=CELLS, supplemental=extras,
                  selectors=read(previous.ROOT / "checks.json")["rules"], summary=result["total"])
    evidence = {"observations.json": SCORES, "projection.json": CELLS}
    _write(folder, "summary", dict(schema=1, engineSha256=engine, panels=panels, evidence=evidence))
    return batches.assemble(previous_at_engine, folder, previous.ROOT, cells, panels)


def timings(folder=ROOT):
    jobs, expected, groups = study.workload(raw(folder))
    _check((len(jobs), len(groups["regular"]), len(groups["protection"])) == (324, 288, 36),
           "different workload")
    reports = {}
    with TemporaryDirectory() as scratch:
        for host in HOSTS:
            path = Path(scratch) / (host + ".json")
            path.write_bytes(gzip.decompress((folder / (host + ".json.gz")).read_bytes()))
            reports[host] = cost.summarize(path, jobs, expected, ENGINE, groups)
    return reports
