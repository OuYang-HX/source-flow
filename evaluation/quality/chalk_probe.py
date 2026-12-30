"""Frozen, explicitly supplied Java classroom snapshots. No filesystem lookup."""
from __future__ import annotations

from hashlib import sha256

from tree_sitter import Parser

from jstring import Inspector, Request
from jstring.languages import grammar
from . import brush_probe as prior, chalk_cost as cost
from .brush_probe import ARMS, FINITE, locator
from .replay import _check, _json
from .scaling import HERE, digest, read

REGISTERED = "d2c9ffb7e097711793c3d878282b7f32bdf02bece852b46dba1904cc0de7b35f"
GENERATOR = "4dc0b9b19cb569f90cdc4eda076df9ae23ce398e48fa66c2ca2425ce3e7da2c8"
ROOT = HERE / "results" / "chalk"
FIELDS = ("id", "file", "source", "start", "end", "providers")


def boards():
    from . import chalk_cases
    record = HERE / "results" / "chalk_cases" / "registration.json"
    _check(digest(record) == REGISTERED and digest(HERE / "chalk_cases.py") == GENERATOR and
           read(record) == chalk_cases.registration(), "different registration")
    cases = chalk_cases.frozen()
    _check(len(cases) == len({r["id"] for r in cases}) == 104 and
           sum(r["group"] == "regular" for r in cases) == 96, "different cohort")
    return cases


def _sources(case):
    providers = case["providers"]
    _check(type(providers) is list and 1 <= len(providers) <= 2 and
           all(type(p) is dict and p.keys() == cost._FIELDS for p in providers), "invalid source metadata")
    files = {r["file"]: r["source"].encode() for r in [case, *providers]}
    _check(len(files) == 1 + len(providers), "duplicate file")
    return files


def _capture(cases, anchors, *, baseline=False):
    arms = ARMS[:1] if baseline else ARMS
    packet = {k: {} for k in arms}
    index = {}
    for case in cases:
        key = case["id"]
        _check(key not in index, "duplicate case")
        # ast-grep observed the consumer in an isolated, numbered file.
        # Restore the registered snapshot name on both sides.
        loc = index[key] = dict(anchors[key], file=case["file"])
        files = _sources(case)
        _check(sha256(files[loc["file"]]).hexdigest() == loc["sha256"], "changed consumer")
        ask = {arm: [Request(loc["file"], *point, FINITE, cost._contract(case, arm))
                     for point in loc["assertions"]] for arm in arms}
        view = Inspector(files)
        for arm in arms:
            packet[arm][key] = [v.to_dict() for v in view.decide_many(ask[arm])]
        other = Inspector(dict(reversed(files.items())))
        for arm in reversed(arms):
            check = [v.to_dict() for v in other.decide_many(ask[arm][::-1])][::-1]
            singles = [Inspector(files).decide(q).to_dict() for q in ask[arm]]
            _check(_json(check) == _json(singles) == _json(packet[arm][key]), "request order changed output")
    _check(index.keys() == anchors.keys(), "different files")
    return dict(anchors=index, **packet)


def capture(binary, *, baseline=False):
    cases = boards()
    prior.branch_study.original.rule_docs("java")
    texts = {r["id"]: r["source"].encode() for r in cases}
    return _capture(cases, locator.locate(binary, "java", texts), baseline=baseline)


def legacy(packet):
    return {k: packet[k] for k in ("anchors", "before")}


def _evidence(cases, packet):
    parser = Parser(grammar("java"))
    links = {k: 0 for k in ARMS}
    for case in cases:
        key = case["id"]
        loc = packet["anchors"][key]
        _check(loc["file"] == case["file"], "wrong consumer")
        files = _sources(case)
        trees = {f: parser.parse(text) for f, text in files.items()}
        for arm in ARMS:
            for reply in packet[arm][key]:
                if reply["reason"] != "solved":
                    continue
                fact = reply["answer"]["facts"][FINITE]
                recorded = set()
                for entry in fact["evidence"]:
                    file = entry["file"]
                    bounds = entry["byteOffset"]
                    a, b = bounds["start"], bounds["end"]
                    token = (file, a, b, entry["role"])
                    _check(file in files and type(a) is type(b) is int and 0 <= a < b <= len(files[file])
                           and token not in recorded and entry["line"] == files[file].count(b"\n", 0, a) + 1,
                           "invalid source evidence")
                    recorded.add(token)
                    if file == case["file"]:
                        continue
                    links[arm] += 1
                    node = trees[file].root_node.descendant_for_byte_range(a, b)
                    expected = {"constant field": "field_declaration", "static helper": "method_declaration"}
                    _check(arm == "after" and node and node.byte_range == (a, b)
                           and expected.get(entry["role"]) == node.type, "different provider declaration")
    return links


def _score(cases, packet, inventory):
    primary = [{k: v for k, v in c.items() if k != "providers"} for c in cases]
    report = prior._primary(primary, packet, inventory=inventory)
    report["providerEvidence"] = _evidence(cases, packet)
    return report


def score(packet):
    return _score(boards(), packet, (104, 96))


def workload(packet):
    jobs, expected = [], {a: {} for a in ARMS}
    groups = {g: [] for g in ("regular", "protection", "both", "gained", "lost", "neither")}
    for case in boards():
        name = case["id"]
        points = packet["anchors"][name]["assertions"]
        target = [case["start"], case["end"]]
        if target not in points:
            continue
        index = points.index(target)
        jobs.append({k: case[k] for k in FIELDS})
        for arm in ARMS:
            expected[arm][name] = packet[arm][name][index]
        a, b = (expected[k][name]["reason"] == "solved" for k in ARMS)
        groups[{(True, True): "both", (True, False): "lost", (False, True): "gained",
                (False, False): "neither"}[a, b]].append(name)
        groups[case["group"]].append(name)
    return jobs, expected, groups
