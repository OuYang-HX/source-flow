"""Carry forward 0.71, adding only audited, conditional classroom observations."""
from pathlib import Path
from tempfile import TemporaryDirectory

from . import atlas, batches, chapter_probe, easel_study, finite_positions, paired_study
from .replay import _check
from .scaling import digest, read


def _location(number, lang):
    _check(number in {n for n, _ in easel_study.probe.MODELS.values()} and lang in chapter_probe.LANGUAGES,
           "unexpected exercise")
    key, = (k for k in chapter_probe.RULES if chapter_probe.EXTENSIONS[k.split("-")[-1]] == lang)
    return key, finite_positions.render({key: chapter_probe.RULES[key]})


def rules(folder, number, lang):
    key, expected = _location(number, lang)
    path = folder / "rules" / (key + ".yml")
    _check(path.read_bytes() == expected, "changed routine selection")
    return path.relative_to(folder).as_posix(), [dict(id=key, yaml=expected.decode())]


def assemble(folder):
    easel_study.observations(folder)
    checks, _ = easel_study.metadata(folder)
    previous, _ = paired_study.metadata()
    prior = paired_study.ROOT
    last = read(prior / "summary.json")
    _check(last["engineSha256"] == previous["engine"] and last["panels"]["studies"] == previous["studies"]
           and all(checks["history"].get(k) == v for k, v in previous["studies"].items()), "missing history")
    cells = read(folder / "projection.json")
    engine = checks["engine"]
    files = ["checks.json", "controls.json", "projection.json", "revisit.json", "canvas-audit.json.gz",
             "border-audit.json.gz", *(n + ext for n in easel_study.probe.SCENARIOS for ext in (".json.gz", ".yml"))]
    evidence = {f: digest(folder / f) for f in files}
    for row in cells:
        code, lang = row["cwe"], row["language"]
        (folder / "rules").mkdir(exist_ok=True)
        key, data = _location(code, lang)
        locator = folder / "rules" / (key + ".yml")
        if not locator.exists():
            locator.write_bytes(data)
        filename, _ = rules(folder, code, lang)
        evidence[filename] = digest(locator)
    panels = dict(supplemental=read(prior / "coverage.json")["classroom"]["supplemental"],
                  studies=checks["studies"], controls=checks["controls"], projection=checks["projection"])
    with TemporaryDirectory() as temp:
        earlier = Path(temp)
        # Record only actual recaptures, including the original disagreements.
        for name in ("facts.csv", "coverage.json"):
            (earlier / name).write_bytes((prior / name).read_bytes())
        atlas._save(earlier / "history.json", checks["history"])
        atlas._save(earlier / "summary.json", dict(schema=1, engineSha256=engine,
                    evidence={"history.json": digest(earlier / "history.json")}))
        atlas._save(folder / "summary.json", dict(schema=1, engineSha256=engine, evidence=evidence, panels=panels))
        return batches.assemble(earlier, folder, prior, cells, panels)
