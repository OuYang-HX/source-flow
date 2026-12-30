"""Recount registered badge exercises, validating both choices and all paired costs."""
from __future__ import annotations

import gzip
from pathlib import Path
from tempfile import TemporaryDirectory

from . import batches, branch_probe, tiles_study as previous, badge_probe as study
from .palette_study import HOSTS
from .replay import _check, _json, _write
from .scaling import digest, read
from .badge_probe import ROOT, cost

ENGINE = "eb61135e3b0d9246b1361da83398dd4c02fdb20599b385b05de74aa96ceb1539"
PRIOR = "093c302e7c3aa38e85c6e2e2671761ea60807f110c4bb4647d222a8f62a08c8b"
RAW = "caf948b2800ebae6245ccac5be2c005b0220bff06c572f1edc35951738fc433c"
LEGACY = "b9aeb9e9ee42288116621e984eac4289bffaa8342c0f92c8fb1748d75f6a90f2"
SCORES = "a054a0e2fb153d02542c7524b29f4974e3b59af5b1ff19fe0afa26c6d5c4c024"

CELLS = "2711ffceb02e8bae045b1896db7de18a2a0da75f7573f0ff80bc8bba158bdf6d"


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
