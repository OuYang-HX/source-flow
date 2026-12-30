"""Extend the last verified table once per batch. Retain every previous row."""
from pathlib import Path
from tempfile import TemporaryDirectory

from . import atlas, batches, finite_positions, ochre_study as prior
from .replay import _check, _json
from .scaling import digest, read


def _locator(code, language):
    name, = (key for key, number in atlas.CELLS.items() if number == code)
    study = atlas.probe(name)
    _check(language in study.LANGUAGES, "no locator for this language")
    key, = (s for s in study.RULES if study.EXTENSIONS[s.split("-")[-1]] == language)
    return key, finite_positions.render({key: study.RULES[key]})


def rules(folder, code, language):
    key, expected = _locator(code, language)
    path = folder / "rules" / (key + ".yml")
    _check(path.read_bytes() == expected, "changed classroom locator")
    return path.relative_to(folder).as_posix(), [dict(id=key, yaml=expected.decode())]


def _previous(path, earlier, checks, engine):
    baseline = read(prior.ROOT / "checks.json")
    _check(read(checks) == dict(baseline, engine=engine), "missing same-engine replay")
    original = prior.observations()
    _check(prior.branch_probe.load(earlier / "answers.json.gz", prior.RAW) == prior.raw(),
           "different predecessor inputs")
    _check((earlier / "observations.json").read_bytes() == _json(original)
           and (earlier / "projection.json").read_bytes() == _json(prior.study.project(original)),
           "different predecessor scores")
    for file in ("facts.csv", "coverage.json"):
        (path / file).write_bytes((prior.ROOT / file).read_bytes())
    signed = read(prior.ROOT / "summary.json")
    evidence = {}
    for file in ("observations.json", "projection.json"):
        evidence[file] = signed["evidence"][file]
        (path / file).write_bytes((earlier / file).read_bytes())
    atlas._save(path / "summary.json", dict(schema=1, engineSha256=engine, evidence=evidence,
                                             panels=signed["panels"]))


def assemble(folder, earlier, earlier_checks):
    atlas.observations(folder)
    cells = read(folder / "projection.json")
    records, _ = atlas.metadata(folder)
    engine = records["engine"]
    _check(not (folder / "summary.json").exists(), "expected an unpublished batch")
    (folder / "rules").mkdir(exist_ok=True)
    evidence = {f: digest(folder / f) for f in ("checks.json", "controls.json", "projection.json")}
    for name in atlas.STUDIES:
        key = name + ".json.gz"
        evidence[key] = digest(folder / key)
    for cell in cells:
        code, language = cell["cwe"], cell["language"]
        key, expected = _locator(code, language)
        path = folder / "rules" / (key + ".yml")
        if not path.exists():
            path.write_bytes(expected)
        relative, _ = rules(folder, code, language)
        evidence[relative] = digest(path)
    supplements = read(prior.ROOT / "coverage.json")["classroom"]["supplemental"]
    panels = dict(supplemental=supplements, studies=records["studies"],
                  controls=evidence["controls.json"], projection=evidence["projection.json"])
    with TemporaryDirectory() as tmp:
        previous = Path(tmp)
        _previous(previous, earlier, earlier_checks, engine)
        atlas._save(folder / "summary.json", dict(schema=1, engineSha256=engine, evidence=evidence,
                                                  panels=panels))
        return batches.assemble(previous, folder, prior.ROOT, cells, panels)
