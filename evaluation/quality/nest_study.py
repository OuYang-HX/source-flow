"""Recount both independent classroom panels and project only new two-sided facts."""
from __future__ import annotations

import gzip
from pathlib import Path
from tempfile import TemporaryDirectory

from . import assertion_study as previous, batches, branch_probe, nest_probe as study
from .nest_probe import ENGINE, ROOT, cost
from .replay import _check, _json, _write
from .scaling import digest, read

RAW = "1cd02d113105f5314437e798184c9b7278dc26e3909f3cef58f73fb460d1e417"
SCORES = "a0dbee3a6aca652fa803ae9f21515b1152aae4c3950410192038fbfba81da4f1"
HOSTS = ("linux-a", "linux-b", "windows")
BOARDS = {834: ("entries", "nested-innermost-entry-budget"),
          407: ("growth", "loop-entry-polynomial-degree-limit")}


def raw(folder=ROOT):
    return branch_probe.load(folder / "answers.json.gz", RAW)


def observations(folder=ROOT, *, binary=None, grammars=None):
    packet = raw(folder)
    if binary is not None:
        _check(_json(study.capture(binary, grammars)) == _json(packet), "changed fresh results")
    result = study.score(packet)
    _check(digest(folder / "observations.json") == SCORES and
           (folder / "observations.json").read_bytes() == _json(result), "changed scores")
    return result


def project(results):
    """Preserve the registered Java and Python iteration observations."""
    cells, extras = [], []
    for number, (key, contract) in BOARDS.items():
        data = results[key]["byLanguage"]
        _check(data.keys() == study.LANGUAGES, "missing language")
        for lang, group in sorted(data.items()):
            regular = group["regular"]
            queue = regular["refined"]
            pos, neg = regular["positives"], regular["negatives"]
            _check(pos and neg and queue["TP"] + queue["FN"] == pos
                   and queue["FP"] + queue["TN"] == neg, "incomplete queue")
            row = dict(cwe=number, language=lang, contract=contract, positive=pos, negative=neg,
                       positiveMissed=queue["FN"], negativeRetained=queue["FP"],
                       unknown=regular["unknown"])
            if number == 834 and lang in {"java", "python"}:
                extras.append(row)
            else:
                cells.append(row)
    return cells, extras


def rules(folder, language):
    expected = study.locator.render(language)
    path = folder / "rules" / (language + ".yml")
    _check(path.read_bytes() == expected, "changed classroom selector")
    return (path.relative_to(folder).as_posix(),
            [dict(id="classroom-" + language, yaml=expected.decode())])


def assemble(previous_at_engine, folder, engine=ENGINE):
    """Extend a live, matching predecessor without replacing older experiments."""
    results = observations(folder)
    cells, extras = project(results)
    metrics = dict(registrations={"entries": study.COUNT, "growth": study.GROWTH},
                   answers=RAW, observations=SCORES, supplemental=extras,
                   summary={k: v["total"] for k, v in results.items()})
    artifacts = {"observations.json": SCORES}
    (folder / "rules").mkdir()
    for language in sorted(study.LANGUAGES):
        path = folder / "rules" / (language + ".yml")
        path.write_bytes(study.locator.render(language))
        artifacts[path.relative_to(folder).as_posix()] = digest(path)
    _write(folder, "summary", dict(schema=1, engineSha256=engine, panels=metrics, evidence=artifacts))
    return batches.assemble(previous_at_engine, folder, previous.ROOT, cells, metrics)


def timings(folder=ROOT):
    jobs, expected, changed, groups = study.workload(raw(folder))
    _check(len(jobs) == 290 and set(groups) == study.LANGUAGES, "incomplete workload")
    reports = {}
    with TemporaryDirectory() as scratch:
        for host in HOSTS:
            path = Path(scratch) / (host + ".json")
            path.write_bytes(gzip.decompress((folder / (host + ".json.gz")).read_bytes()))
            reports[host] = cost.summarize(path, jobs, expected, changed, ENGINE, groups)
    return reports
