"""Post-hoc explanations for every changed review decision in a verified pair.

This audit cannot change either run. It replays the exact #111 captures for
changed cases, checks the published decision and queries block reachability.
"""
from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from jstring import Inspector

from . import measure, probe, scenarios, suite
from .compare import _check


def differences(old, new):
    edits = {}
    for a, b in zip(old, new, strict=True):
        _check(a["number"] == b["number"], "different case order")
        if not a["profiles"] and not b["profiles"]:
            continue
        left, right = (r["profiles"]["guarded"]["scenarios"] for r in (a, b))
        _check(left.keys() == right.keys(), "different review population")
        moves = {key: "added" if right[key][1] else "removed"
                 for key, counts in left.items() if bool(counts[1]) != bool(right[key][1])}
        if moves:
            edits[a["number"]] = b, moves
    return edits


def _classify(fact):
    if fact.get("complete") is not True or type(fact.get("mayReach")) is not bool:
        return "unknown"
    return "possible" if fact["mayReach"] else "excluded"


def _one(case, sources, captures, row, moves, totals):
    roots, observations = probe.inspect(sources, captures)
    _check(measure.record(case, roots, observations) == row, "audit replay differs from current ledger")
    filenames = tuple(sources)
    view = Inspector(sources)
    decisions = []
    for item, decision in probe.decisions(observations, True):
        point = item.site
        facts = view.at(filenames[item.file], point.start, point.end, facts="reachability,state")["facts"]
        decisions.append((item, decision, facts))
    groups = scenarios.scenario_groups(case, roots)
    for label, move in moves.items():
        counter = totals.setdefault(str(case.cwe), {}).setdefault(move, Counter())
        counter["scenarios"] += 1
        hits = 0
        for item, decision, facts in decisions:
            if probe.CATEGORIES[item.site.rule] != case.cwe or (item.file, item.method) not in groups[label]:
                continue
            hits += 1
            reach = facts["reachability"]
            counter[_classify(reach)] += 1
            counter["sites"] += 1
            counter[decision] += 1
            roles = {step["role"] for f in facts.values() for step in f.get("evidence", ())}
            counter["withFieldEvidence"] += int("field" in roles)
        _check(hits == row["profiles"]["guarded"]["scenarios"][label][0] > 0, "missing decision")


def audit(old, new, path, executable):
    with (old / "cases.jsonl").open("rb") as a, (new / "cases.jsonl").open("rb") as b:
        edits = differences(map(json.loads, a), map(json.loads, b))
    totals = {}
    with suite.open_suite(path) as (archive, cases, _), TemporaryDirectory() as temp:
        rule = Path(temp) / "suite.yml"
        rule.write_bytes(probe.rule_text().encode())
        for number, (row, moves) in edits.items():
            case = cases[number - 1]
            group = {f"F{number:05d}_{i}.java": archive.read(f.path) for i, f in enumerate(case.files)}
            with TemporaryDirectory(dir=temp) as directory:
                for name, source in group.items():
                    (Path(directory) / name).write_bytes(source)
                hits = probe.scan(executable, rule, Path(directory), group)
            _one(case, group, hits, row, moves, totals)
    return {"cases": len(edits), "byCwe": totals}
