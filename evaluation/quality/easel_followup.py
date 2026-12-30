"""Post-capture diagnostics. Never replace the frozen grades or eligibility."""
from __future__ import annotations

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from tree_sitter import Parser

from jstring.languages import grammar
from evaluation.cwe.replay import engine_digest
from . import atlas, branch_probe, easel_probe as probe, easel_study as study, finite_positions
from . import trellis_oracle as checker
from .replay import _check, _json
from .scaling import HERE, digest, read


def argument(language, source, start, end):
    """Compose the independent operand reader with its caller graph.

    Names in discarded statements may denote external observations.
    This small syntax exercise assumes scalar inputs passed by value.
    It does not establish parameter passing in C++.
    """
    try:
        checker.require(language in checker._JS | {"java", "c", "cpp", "go", "rust", "python"})
        data = source.encode()
        checker.require(0 <= start < end <= len(data) <= 16384)
        tree = Parser(grammar(language)).parse(data).root_node
        checker.require(not tree.has_error and tree.descendant_count <= 4096)
        fns = checker.definitions(language, tree)
        owner, = (name for name, fn in fns.items()
                  if any(s.start_byte <= start and s.end_byte >= end for s in fn.statements))
        reader = checker.Program(language, fns, (start, end))
        for name in fns:
            reader.summarize(name)
        checker.require(reader.actual is not None)
        pending, visited, groups, leaves = [(owner, reader.actual)], set(), set(), set()
        work = 0
        while pending:
            name, inputs = pending.pop()
            if (name, inputs) in visited:
                continue
            visited.add((name, inputs))
            params = fns[name].params
            parameter = not inputs.isdisjoint(params.values())
            if parameter and reader.incoming[name]:
                for caller, args in reader.incoming[name]:
                    work += len(inputs) + sum(map(len, args)) + 1
                    checker.require(work <= 100000)
                    pending.append((caller, checker.substitute(inputs, params, args)))
            else:
                groups.add("parameter-component" if parameter else "literal-only")
                leaves.update(inputs)
        return dict(expected=groups.pop() if len(groups) == 1 else "mixed",
                    leaves=[list(pair) for pair in sorted(leaves)])
    except (ValueError, LookupError, RecursionError, ImportError):
        return None


def operands(folder):
    checks = study.metadata(folder)[0]
    info = checks["studies"]["border"]
    earlier = branch_probe.load(folder / "border-audit.json.gz", info["audit"])
    rows = []
    for case, comparison in zip(probe.boards("border"), earlier, strict=True):
        _check(case["id"] == comparison["id"], "wrong independent identifier")
        independent = argument(*(case[k] for k in ("language", "source", "start", "end")))
        rows.append(dict(comparison, followup=independent))
    return rows


def selector():
    """Ask for binary expressions in every grammar, independent of a projection alias."""
    rules = probe.rules("surround")
    _check(rules.pop("expression-sql") == "term", "unexpected previous SQL syntax")
    return dict(rules, **{"binary-sql": "binary_expression"})


def sql_points(cases, binary=None):
    texts = {c["id"] + s: c[s]["source"] for c in cases for s in probe.SIDES if c["language"] == "sql"}
    found = {}
    if binary:
        names = {k: f"Art{i}.sql" for i, k in enumerate(texts)}
        inputs = {names[k]: (None, src, []) for k, src in texts.items()}
        with patch.dict(os.environ, AST_GREP=str(binary)):
            hits = finite_positions.collect(inputs, {"binary-sql": selector()["binary-sql"]})
        return {k: sorted([a, b] for _, a, b in hits[f]) for k, f in names.items()}
    parser = Parser(grammar("sql"))
    for k, s in texts.items():
        ranges = []
        stack = [parser.parse(s.encode()).root_node]
        while stack:
            node = stack.pop()
            if node.type == selector()["binary-sql"]:
                ranges.append(list(node.byte_range))
            stack.extend(node.named_children)
        found[k] = sorted(ranges)
    return found


def _new_answers(cases, anchors, baseline):
    rows = {}
    for c in cases:
        if c["language"] == "sql" and probe.located("surround", c, anchors):
            rows[c["id"]] = probe.reports(probe.job("surround", c), baseline)
    return rows


def _control(path, binary):
    _check(engine_digest() == study.PREVIOUS, "wrong control version")
    cases = probe.boards("surround")
    anchors = sql_points(cases, binary)
    atlas._save(path, dict(anchors=anchors, answers=_new_answers(cases, anchors, True)))


def _compose(folder, extra):
    original = study.load(folder, "surround", study.metadata(folder)[0])
    cases = probe.boards("surround")
    anchors = dict(original["anchors"], **extra["anchors"])
    answers = {k: v for k, v in original["answers"].items()
               if k not in {c["id"] for c in cases if c["language"] == "sql"}}
    answers.update(extra["answers"])
    _check(extra["anchors"] == sql_points(cases), "unexpected updated SQL syntax")
    _check(answers.keys() == {c["id"] for c in cases if probe.located("surround", c, anchors)},
           "responses differ from selected population")
    records = []
    for c in cases:
        key = c["id"]
        row = dict(id=key, split=c["split"], group=c["group"], language=c["language"], model="surround",
                   positive=probe._positive(c), expected=c["expected"])
        if key in answers:
            a, b = answers[key]
            row.update(before=probe._edit(c, a), after=probe._edit(c, b),
                       queue=[side["summary"]["needsReview"] for side in (a, b)],
                       pairs=b["contextPairing"]["paired"], limited=b["contextPairing"]["limited"],
                       hint=next((i["difference"]["kind"] for i in b["items"] if "difference" in i), "absent"))
        else:
            for arm in probe.SIDES:
                row[arm] = dict(sent=False, outcome="missed")
        records.append(row)
    return probe.summary("surround", records, sum(map(len, anchors.values())), len(answers))


def collect(before, folder, out, binary):
    engine = engine_digest()
    _check(engine == study.metadata(folder)[0]["engine"], "wrong diagnostic version")
    out.mkdir()
    with TemporaryDirectory() as work:
        control = Path(work) / "prior.json"
        child = study._CHILD.replace("easel_study import _control", "easel_followup import _control")
        subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", "-c", child, before.resolve(),
                        HERE.parents[1], control.resolve(), binary.resolve()], check=True)
        old = read(control)
    cases = probe.boards("surround")
    anchors = sql_points(cases, binary)
    answers = _new_answers(cases, anchors, False)
    extra = dict(anchors=anchors, answers=answers)
    _check(_json(old) == _json(probe.prior.legacy(extra)), "different prior answers")
    (out / "surround.yml").write_bytes(finite_positions.render(selector()))
    seal = dict(engine=engine, checks=digest(folder / "checks.json"), controls=atlas._hash(old),
                rules=digest(out / "surround.yml"),
                sql=branch_probe.save(out / "sql.json.gz", extra),
                audit=branch_probe.save(out / "operands.json.gz", operands(folder)))
    atlas._save(out / "checks.json", seal)
    atlas._save(out / "scores.json", recount(folder, out))


def recount(folder, out):
    checks = read(out / "checks.json")
    _check(checks["engine"] == study.metadata(folder)[0]["engine"]
           and checks["rules"] == digest(out / "surround.yml")
           and (out / "surround.yml").read_bytes() == finite_positions.render(selector())
           and checks["checks"] == digest(folder / "checks.json"), "different diagnostic materials")
    rows = branch_probe.load(out / "operands.json.gz", checks["audit"])
    _check(rows == operands(folder), "different supplemental audit")
    extra = branch_probe.load(out / "sql.json.gz", checks["sql"])
    _check(checks["controls"] == atlas._hash(probe.prior.legacy(extra)), "changed SQL controls")
    summary = _compose(folder, extra)
    summary.pop("records")
    report = Counter()
    for row in rows:
        if row["label"] is None:
            report["guardAbstentions" if row["followup"] is None else "guardAnswers"] += 1
            continue
        if row["followup"] is not None:
            report["checked"] += 1
            if row["followup"] != row["label"]:
                report["disagreement"] += 1
            if row["after"] is None:
                report["unknown"] += 1
            elif row["after"] != row["followup"]:
                report["different"] += 1
        else:
            report["notChecked"] += 1
    return dict(operands={k: report[k] for k in ("checked", "disagreement", "unknown", "different", "notChecked",
                                                    "guardAbstentions", "guardAnswers")},
                surround=summary)


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    args = cli.add_subparsers(required=True, dest="mode")
    live = args.add_parser("capture")
    for name in ("before", "folder", "out", "binary"):
        live.add_argument("--" + name, type=Path, required=True)
    args.add_parser("check")
    opts = cli.parse_args(argv)
    if opts.mode == "capture":
        collect(opts.before, opts.folder, opts.out, opts.binary)
    else:
        path = study.ROOT / "followup"
        results = recount(study.ROOT, path)
        _check(_json(results) == (path / "scores.json").read_bytes(), "changed diagnostic scores")
        print(json.dumps(results["operands"], sort_keys=True))


if __name__ == "__main__":
    main()
