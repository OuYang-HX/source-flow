"""Recount registered pastel exercises, validating both choices and all paired costs."""
from __future__ import annotations

import gzip
from pathlib import Path
from tempfile import TemporaryDirectory

from . import batches, branch_probe, gouache_study as previous, pastel_probe as study
from .palette_study import HOSTS
from .replay import _check, _json, _write
from .scaling import digest, read
from .pastel_probe import ROOT, cost

ENGINE = "a1218dbc39e608c8a5039c52bcee54f675d1cdc28bd09739045ce1cc05d0c6fb"
PRIOR = "29292315228319c827dede42f43d62000562fbea7487674975c255032a278eb6"
RAW = "5d07412cc06eb97575b3083bd5ccfdeda20142364570fc17308bccfc53ec399d"
LEGACY = "20478544d05161d105a358a4aed1211cc05e8d3dfc6d32c70ff233190a445b51"
SCORES = "619d806569b00604c2c175122f3d217f09e519ca4f9a6c36b2c57ea8ca92a6d5"

CELLS = "475b4e3048229f28eab2c9df5caede638a18791a9d4c2942bfc859b55c09b7bd"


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
    path = folder / "projection.json"
    _check(digest(path) == CELLS and path.read_bytes() == _json(study.project(report)),
           "different projection")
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


def _locator(language):
    key, = (k for k in study.RULES if study.EXTENSIONS[k.split("-")[-1]] == language)
    return key, study.finite_positions.render({key: study.RULES[key]})


def rules(folder, language):
    key, content = _locator(language)
    path = folder / "rules" / (language + ".yml")
    _check(path.read_bytes() == content, "changed classroom selector")
    return path.relative_to(folder).as_posix(), [dict(id=key, yaml=content.decode())]


def assemble(previous_at_engine, folder, engine=ENGINE):
    result = observations(folder)
    cells = study.project(result)
    extras = read(previous_at_engine / "coverage.json")["classroom"]["supplemental"]
    _check(extras == read(previous.ROOT / "coverage.json")["classroom"]["supplemental"],
           "changed previous supplements")
    paths = folder / "rules"
    paths.mkdir(exist_ok=True)
    selectors = {}
    for lang in sorted(study.LANGUAGES):
        path = paths / (lang + ".yml")
        if not path.exists():
            path.write_bytes(_locator(lang)[1])
        key, _ = rules(folder, lang)
        selectors[key] = digest(path)
    panels = dict(registration=study.REGISTERED, answers=RAW, legacy=LEGACY, observations=SCORES,
                  projection=CELLS, supplemental=extras, selectors=selectors, summary=result["total"])
    evidence = {"observations.json": SCORES, "projection.json": CELLS, **selectors}
    _write(folder, "summary", dict(schema=1, engineSha256=engine, panels=panels, evidence=evidence))
    return batches.assemble(previous_at_engine, folder, previous.ROOT, cells, panels)
