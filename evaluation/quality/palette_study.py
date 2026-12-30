"""Recount the two classroom panels. Only explicit, two-sided conditions enter the index."""
from __future__ import annotations

import gzip
from pathlib import Path
from tempfile import TemporaryDirectory

from . import batches, branch_probe, nest_study as previous, palette_probe as study
from .palette_probe import ENGINE, ROOT, cost
from .replay import _check, _json, _write
from .scaling import digest, read

RAW = "b48d236cd9a29541bee602a78e33804b08b04c7c0b6f212e76e0aca5f68b3ebe"
LEGACY = "f91ce17d786380adc897b2329aa6a35897f2ae1406daad0b1a614acd9770a2d6"
SCORES = "7b5a892114c9275d137d1770e0f1af760849ac266558339618ee641ffdf2d3bb"
HOSTS = ("linux-a", "linux-b", "windows")
NATIVE = frozenset({"c", "cpp"})
BOARDS = {130: ("length-prefix", "declared-following-element-count", study.LANGUAGES),
          463: ("no-loss", "no-net-marker-loss", NATIVE),
          464: ("no-gain", "no-net-marker-gain", NATIVE)}


def raw(folder=ROOT):
    return branch_probe.load(folder / "answers.json.gz", RAW)


def observations(folder=ROOT, *, binary=None, grammars=None):
    packet = raw(folder)
    legacy = branch_probe.load(folder / "legacy.json.gz", LEGACY)
    _check(_json(study.legacy(packet)) == _json(legacy), "changed baseline answers")
    if binary is not None:
        _check(_json(study.capture(binary, grammars)) == _json(packet), "changed fresh results")
    result = study.score(packet)
    _check(digest(folder / "observations.json") == SCORES and
           (folder / "observations.json").read_bytes() == _json(result), "changed scores")
    return result


def project(results):
    cells = []
    data = results["byLanguage"]
    _check(data.keys() == study.LANGUAGES and not results["scalar"]["storageErrors"],
           "missing language or wrong storage")
    for number, (key, contract, languages) in BOARDS.items():
        for lang in sorted(languages):
            group = data[lang]
            regular = group["metrics"][key]
            queue = regular["refined"]
            pos, neg = regular["positives"], regular["negatives"]
            _check(pos and neg and queue["TP"] + queue["FN"] == pos
                   and queue["FP"] + queue["TN"] == neg and not group["wrong"]
                   and not regular["wrong"] and group["guards"] == group["passed"] > 0,
                   "ineligible classroom evidence")
            cells.append(dict(cwe=number, language=lang, contract=contract, positive=pos,
                              negative=neg, positiveMissed=queue["FN"],
                              negativeRetained=queue["FP"], unknown=regular["unknown"]))
    return cells


def rules(folder, language):
    expected = study.locator.render(language)
    path = folder / "rules" / (language + ".yml")
    _check(path.read_bytes() == expected, "changed classroom selector")
    return (path.relative_to(folder).as_posix(),
            [dict(id="palette-" + language, yaml=expected.decode())])


def assemble(previous_at_engine, folder, engine=ENGINE):
    results = observations(folder)
    cells = project(results)
    extras = read(previous_at_engine / "coverage.json")["classroom"]["supplemental"]
    _check(extras == previous.project(previous.observations())[1], "changed earlier supplements")
    metrics = dict(registrations={k: v[0] for k, v in study.REGISTRATIONS.items()},
                   answers=RAW, legacy=LEGACY, observations=SCORES, supplemental=extras,
                   summary=results["total"], scalar=results["scalar"]["summary"])
    artifacts = {"observations.json": SCORES}
    (folder / "rules").mkdir()
    for language in sorted(study.LANGUAGES):
        path = folder / "rules" / (language + ".yml")
        path.write_bytes(study.locator.render(language))
        artifacts[path.relative_to(folder).as_posix()] = digest(path)
    _write(folder, "summary", dict(schema=1, engineSha256=engine, panels=metrics, evidence=artifacts))
    return batches.assemble(previous_at_engine, folder, previous.ROOT, cells, metrics)


def timings(folder=ROOT):
    jobs, expected, groups = study.workload(raw(folder))
    _check(len(jobs) == 363 and len(groups["regular"]) == 330 and
           len(groups["protection"]) == 33, "incomplete workload")
    reports = {}
    with TemporaryDirectory() as scratch:
        for host in HOSTS:
            path = Path(scratch) / (host + ".json")
            path.write_bytes(gzip.decompress((folder / (host + ".json.gz")).read_bytes()))
            reports[host] = cost.summarize(path, jobs, expected, ENGINE, groups)
    return reports
