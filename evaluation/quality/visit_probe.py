"""Registered neutral visit panel and unchanged decision workloads for cost comparisons."""
from hashlib import sha256
from tree_sitter import Parser

from jstring.languages import grammar
from . import branch_study as prior, visit_cases as cases, visit_cost as cost, visit_grading as grading
from .branch_probe import FINITE, _measure, _reverse
from .replay import _check
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "visits"
REGISTER = ROOT.parent / "visit_cases" / "registration.json"
REGISTER_SHA = "8d4d27c769c931d62836f0e4b866ba6bdc4ed63107330c931f944f34eb8dbf02"
BASE = "3af1a27cd080c3a0c8d79b9cd3c3dfcc7d2511612c9258bf85fe9f37bb0ccefc"


def board():
    _check(digest(REGISTER) == REGISTER_SHA and read(REGISTER) == cases.registration(),
           "changed visit reference")
    return cases.frozen()


def capture(binary):
    prior.original.rule_docs("java")
    texts = {case["id"]: case["source"].encode() for case in board()}
    packet = _measure(texts, binary, (FINITE,))
    _reverse(texts, FINITE, packet)
    return packet


def check(packet):
    """Align fixed target spans. Other assertions are also archived and replayed."""
    puzzles = board()
    parser = Parser(grammar("java"))
    expected, jobs, grouped = {}, [], {}
    _check(set(packet) == {"anchors", FINITE} and packet["anchors"].keys() == packet[FINITE].keys()
           == {p["id"] for p in puzzles}, "changed inventory")
    for index, case in enumerate(puzzles):
        key, source, span = case["id"], case["source"].encode(), [case["start"], case["end"]]
        loc = packet["anchors"][key]
        root = parser.parse(source).root_node
        pending, declarations, sites = [root], [], []
        while pending:
            node = pending.pop()
            if node.type == "method_declaration":
                declarations.append(list(node.byte_range))
            if node.type == "assert_statement":
                sites.append(list(node.byte_range))
            pending.extend(reversed(node.named_children))
        file = f"Unit{index}.java"
        _check(not root.has_error and len(declarations) == 1 and span in sites and
               loc == dict(sha256=sha256(source).hexdigest(), file=file,
                           declarations=declarations, assertions=sites) and
               len(sites) == len(packet[FINITE][key]), "changed visit locations")
        for point, reply in zip(sites, packet[FINITE][key], strict=True):
            _check(declarations[0][0] <= point[0] < point[1] <= declarations[0][1],
                   "unowned assertion")
            prior.grading.validate(reply, FINITE, point, file)
        case["file"] = file
        expected[key] = packet[FINITE][key][sites.index(span)]
        jobs.append({k: case[k] for k in ("id", "source", "file", "start", "end")})
        grouped.setdefault(case["group"], []).append(key)
    return grading.grade(puzzles, expected), jobs, expected, grouped


def workload(packet, *, archive=None):
    """Source payloads stay local. All timing groups are independent of predictions."""
    _, jobs, expected, groups = check(packet)
    old = prior.raw()
    sources = prior.trial.inputs(archive) if archive is not None else None
    for group in ("primary", "public"):
        locators, answers = prior.trial.workload(old, group)
        selected = []
        for row in locators:
            key = row["id"]
            selected.append(key)
            expected[key] = answers[key][FINITE]
            if sources is not None:
                source = sources[group][row.pop("index")]
                _check(sha256(source).hexdigest() == row.pop("sourceSha256"), "wrong older fixture")
                row["source"] = source.decode("utf-8")
            jobs.append(row)
        groups[group] = selected
    groups["new"] = [c["id"] for c in board()]
    _check(len(expected) == len(jobs) == 124 + 136 + 98, "incomplete workload")
    return jobs, expected, groups


def run(path, packet, base, head, archive):
    jobs, _, _ = workload(packet, archive=archive)
    cost.measure(path, jobs, base, head)
