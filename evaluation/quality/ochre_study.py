"""Recount registered ochre exercises, validating both choices and all paired costs."""
from __future__ import annotations

import gzip
from pathlib import Path
from tempfile import TemporaryDirectory

from . import batches, branch_probe, pastel_study as previous, ochre_probe as study
from .palette_study import HOSTS
from .replay import _check, _json, _write
from .scaling import digest, read
from .ochre_probe import ROOT, cost

ENGINE = "a1f4c8a37a23ba067a6dce67076da51478292371a9eb12e8d7cbde07fac4d655"
PRIOR = "1d8c0f105be056ce36f8ce6c6efdaeb3e6697d541a3fe7ea244395e05f7b8efb"
RAW = "a4aa9e9b942ecc31fdc615498837ce81eb92c62ee3dad7cc234c30b9fdde1445"
LEGACY = "2f3dc6c7fa05eb0dc8fef04ee59b1eebc9c7282d043cfd55b6ea740fac306308"
SCORES = "54bf0dfb81de940f03354fa0203241939a49b91c5cd8c7ee4a1971a5ffa47588"

CELLS = "1faac24c9d21f2cc7b31137f2b234313b4161a87f591d4694a89fe35e5a5d5a4"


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
    _check((len(jobs), len(groups["regular"]), len(groups["protection"])) == (448, 384, 64),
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
