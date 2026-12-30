"""Recount registered gouache exercises, validating both choices and all paired costs."""
from __future__ import annotations

import gzip
from pathlib import Path
from tempfile import TemporaryDirectory

from . import batches, branch_probe, badge_study as previous, gouache_probe as study
from .palette_study import HOSTS
from .replay import _check, _json, _write
from .scaling import digest, read
from .gouache_probe import ROOT, cost

ENGINE = "05a39a47e4d1c1f16eaa237d957e5d42ce09a077468c6d85d856ca8093fb5b01"
PRIOR = "189c2306a378c2ef0b81a9d8ae33b517ee0a76da0ecdac2af7c481a79ffc009b"
RAW = "93d4eb96a5b7fb2af076d576c5f8537f8b67a83bc6e9a443e41ae806ef438faa"
LEGACY = "a7e8f2a5cae03cce877394eca74ced15812b9e86dbf0da3e2c3828eeabd4c7b8"
SCORES = "7a862fb4235ff9d1d1d11059b864599a101b524d068fcf3c8ac7141e53ae2975"

CELLS = "84d7b660dac76c8b0a94c8d878aed055e72abcf61c65950a2d8e690a8a1a86a9"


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
