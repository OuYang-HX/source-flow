"""Collect choices once for the 0.74 batch and keep calibration and holdout separate."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from evaluation.cwe.replay import engine_digest
from . import atlas, branch_probe, easel_study as prior, fresco_probe as probe
from .replay import _check, _json
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "fresco"
PREVIOUS = "2f47e8dff15563364da8378aa97a1281abd22947031cf6de9bc6f7b92b335fc4"
_CHILD = prior._CHILD.replace("easel_study import _control", "fresco_study import _control")


def register():
    """Only generator and input hashes. No scanner or analysis is invoked."""
    return {name: probe.registration(name)[1] for name in probe.SCENARIOS}


def _control(folder, binary):
    _check(engine_digest() == PREVIOUS, "expected 0.73")
    folder.mkdir()
    observed = {}
    for name in probe.SCENARIOS:
        packet = probe.capture(name, binary, baseline=True)
        observed[name] = branch_probe.save(folder / (name + ".json.gz"), packet)
    _check(engine_digest() == PREVIOUS, "baseline changed")
    atlas._save(folder / "controls.json", dict(engine=PREVIOUS, studies=observed))


def history():
    before = prior.metadata()[0]
    _check(before["engine"] == PREVIOUS, "expected the preceding edition")
    return {name: {k: row[k] for k in ("raw", "scores")} for name, row in before["studies"].items()}


def _replay(binary):
    expected = history()
    for name in prior.probe.SCENARIOS:
        packet = prior.probe.capture(name, binary)
        _check(expected[name] == dict(raw=atlas._hash(packet), scores=atlas._hash(prior.probe.score(name, packet))),
               "earlier grade or response changed: " + name)
    return expected


def collect(folder, controls, binary):
    control = read(controls / "controls.json")
    engine = engine_digest()
    _check(engine != PREVIOUS == control["engine"] and set(control["studies"]) == set(probe.SCENARIOS),
           "different controls")
    folder.mkdir()
    atlas._save(folder / "controls.json", control)
    rules = folder / "rules"
    rules.mkdir()
    past = _replay(binary)
    summary = {}
    for name in probe.SCENARIOS:
        files = {}
        for path, data in probe.selectors(name).items():
            with (rules / path).open("xb") as handle:
                handle.write(data)
            files[path] = digest(rules / path)
        packet = probe.capture(name, binary)
        raw = branch_probe.save(folder / (name + ".json.gz"), packet)
        old = branch_probe.load(controls / (name + ".json.gz"), control["studies"][name])
        _check(_json(old) == _json(probe.earlier.legacy(packet)), "different version with identical inputs: " + name)
        scores = probe.score(name, packet)
        summary[name] = dict(raw=raw, scores=atlas._hash(scores), rules=files)
        if name == "toggle":
            atlas._save(folder / "predicates.json", probe.detail(scores["records"]))
        print(name, raw, flush=True)
    audit = branch_probe.save(folder / "audit.json.gz", probe.audit())
    answers, results = probe.revisit(binary)
    again = branch_probe.save(folder / "previous.json.gz", answers)
    _check(engine_digest() == engine, "engine changed during capture")
    atlas._save(folder / "checks.json", dict(engine=engine, studies=summary, history=past, audit=audit,
                controls=atlas._hash(control), earlier=again, earlierScores=atlas._hash(results),
                predicates=digest(folder / "predicates.json"), registration=digest(probe.REGISTER)))


def capture(before, folder, binary):
    with TemporaryDirectory() as tmp:
        controls = Path(tmp) / "controls"
        subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", "-c", _CHILD, before.resolve(),
                        HERE.parents[1], controls.resolve(), binary.resolve()], check=True)
        collect(folder, controls, binary)


def metadata(folder=ROOT):
    checks, control = read(folder / "checks.json"), read(folder / "controls.json")
    _check(control["engine"] == PREVIOUS != checks["engine"] and history() == checks["history"]
           and atlas._hash(control) == checks["controls"]
           and set(control["studies"]) == set(checks["studies"]) == set(probe.SCENARIOS)
           and digest(probe.REGISTER) == checks["registration"]
           and digest(folder / "predicates.json") == checks["predicates"], "different study materials")
    return checks, control


def load(folder, name, checks):
    _check(name in probe.SCENARIOS, "unexpected panel")
    return branch_probe.load(folder / (name + ".json.gz"), checks["studies"][name]["raw"])


def observations(folder=ROOT):
    checks, control = metadata(folder)
    results = {}
    for name in probe.SCENARIOS:
        info = checks["studies"][name]
        files = probe.selectors(name)
        _check(set(files) == set(info["rules"]), "different syntactic selectors")
        for filename, data in files.items():
            path = folder / "rules" / filename
            _check(path.read_bytes() == data and digest(path) == info["rules"][filename], "changed rule bytes")
        packet = load(folder, name, checks)
        _check(atlas._hash(probe.earlier.legacy(packet)) == control["studies"][name], "different controls")
        scores = probe.score(name, packet)
        _check(atlas._hash(scores) == info["scores"], "changed grading")
        if name == "toggle":
            _check((folder / "predicates.json").read_bytes() == _json(probe.detail(scores["records"])),
                   "different per-predicate numbers")
        results[name] = scores
    audit = branch_probe.load(folder / "audit.json.gz", checks["audit"])
    _check(_json(audit) == _json(probe.audit()), "different independent truth table")
    previous = branch_probe.load(folder / "previous.json.gz", checks["earlier"])
    again, scores = probe.revisit(None, previous)
    _check(again == previous and atlas._hash(scores) == checks["earlierScores"], "different prior grades")
    return dict(results, **scores)


def question(number, language, folder=ROOT):
    """Separate teaching results, leaving the earlier pair observations intact."""
    from jstring.languages import canonical
    lang = canonical(language)
    _check(number in probe.FIXED and lang in probe.EXT, "expected 570 or 571 and a supported grammar")
    checks = metadata(folder)[0]
    key = str(number) + "/" + lang
    file = lang + ".yml"
    path = folder / "rules" / file
    _check(digest(path) == checks["studies"]["toggle"]["rules"][file], "different Boolean locator")
    return dict(cwe=number, language=lang, study="fresco", scope="independent Boolean classroom inputs",
                target=probe.FIXED[number], rule="rules/" + file, ruleSha256=digest(path),
                evaluation=read(folder / "predicates.json")[key])


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    modes = cli.add_subparsers(dest="mode", required=True)
    live = modes.add_parser("capture")
    for key in ("before", "out", "binary"):
        live.add_argument("--" + key, type=Path, required=True)
    check = modes.add_parser("check")
    check.add_argument("--folder", type=Path, default=ROOT)
    check.add_argument("--study", choices=(*probe.SCENARIOS, "columns_again", "stencil_again"))
    lookup = modes.add_parser("question")
    lookup.add_argument("number", type=int, choices=sorted(probe.FIXED))
    lookup.add_argument("language")
    args = cli.parse_args(argv)
    if args.mode == "capture":
        capture(args.before, args.out, args.binary)
    elif args.mode == "question":
        print(json.dumps(question(args.number, args.language), sort_keys=True))
    else:
        reports = observations(args.folder)
        print(json.dumps(reports[args.study] if args.study else {k: v["total"] for k, v in reports.items()},
                         sort_keys=True, ensure_ascii=False))


if __name__ == "__main__":
    main()
