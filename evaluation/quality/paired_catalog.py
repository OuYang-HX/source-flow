"""Append only independently eligible held-out cells to the intact 0.70 ledger."""
from pathlib import Path
from tempfile import TemporaryDirectory

from . import atlas, batches, finite_positions, paired_study as study, ports_probe as ports
from .replay import _check
from .scaling import digest, read


def _location(number, lang):
    _check(number in {n for n, _ in ports.MODELS.values()} and lang in ports.LANGUAGES,
           "unexpected component claim")
    key, = (k for k in ports.RULES if ports.EXTENSIONS[k.split("-")[-1]] == lang)
    return key, finite_positions.render({key: ports.RULES[key]})


def rules(folder, number, lang):
    key, expected = _location(number, lang)
    path = folder / "rules" / (key + ".yml")
    _check(path.read_bytes() == expected, "changed component locator")
    return path.relative_to(folder).as_posix(), [dict(id=key, yaml=expected.decode())]


def assemble(folder):
    study.observations(folder)
    checks, _ = study.metadata(folder)
    prior, _ = atlas.metadata(atlas.ROOT)
    previous = read(atlas.ROOT / "summary.json")
    _check(previous["engineSha256"] == prior["engine"] and
           previous["panels"]["studies"] == prior["studies"] == checks["history"], "missing history")
    cells = read(folder / "projection.json")
    engine = checks["engine"]
    (folder / "rules").mkdir(exist_ok=True)
    files = ["checks.json", "controls.json", "projection.json", *(k+".json.gz" for k in study.STUDIES)]
    evidence = {f: digest(folder / f) for f in files}
    for row in cells:
        code, lang = row["cwe"], row["language"]
        key, data = _location(code, lang)
        locator = folder / "rules" / (key + ".yml")
        if not locator.exists():
            locator.write_bytes(data)
        filename, _ = rules(folder, code, lang)
        evidence[filename] = digest(locator)
    supplements = read(atlas.ROOT / "coverage.json")["classroom"]["supplemental"]
    panels = dict(supplemental=supplements, studies=checks["studies"],
                  controls=evidence["controls.json"], projection=evidence["projection.json"])
    with TemporaryDirectory() as temp:
        earlier = Path(temp)
        # All 11 earlier raw answers and their scores were replayed. This
        # bridge carries only those digests, never a fabricated live report.
        for name in ("facts.csv", "coverage.json"):
            (earlier / name).write_bytes((atlas.ROOT / name).read_bytes())
        atlas._save(earlier / "history.json", checks["history"])
        atlas._save(earlier / "summary.json", dict(schema=1, engineSha256=engine,
                    evidence={"history.json": digest(earlier / "history.json")}))
        atlas._save(folder / "summary.json", dict(schema=1, engineSha256=engine, evidence=evidence, panels=panels))
        return batches.assemble(earlier, folder, atlas.ROOT, cells, panels)
