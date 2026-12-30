"""Recount registered tint exercises, validating both choices and all paired costs."""
from __future__ import annotations

import gzip
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from . import branch_probe, tint_probe as study
from .palette_study import HOSTS
from .replay import _check, _json
from .scaling import digest, read
from .tint_probe import ROOT, cost

ENGINE = "a6e8bff9216589b8d543d76bca5356c44620feb89d253c55dafdd39d905b7946"
PRIOR = "c94944a0e8fe5a1fede1bdcf1dfc3049569fae580bae90d3c9038414f2fd23a9"
RAW = "0cdfcec45875aef0d68603ca98c16eb544b497d218f700873b8fcd5847f637a5"
LEGACY = "92cf57951bf22e9d6220f6d0f011476c83895df2eb406ce0100a8824fce89e64"
SCORES = "68e4c04018f785e6c058aadfac406fdbfd4fab88d7a918d1be4f77d50c92bdac"


def raw(folder=ROOT):
    return branch_probe.load(folder / "answers.json.gz", RAW)


def observations(folder=ROOT, *, binary=None):
    packet = raw(folder)
    old = branch_probe.load(folder / "legacy.json.gz", LEGACY)
    _check(_json(study.legacy(packet)) == _json(old), "different baseline")
    if binary is not None:
        _check(_json(study.capture(binary)) == _json(packet), "different replay")
    report = audited(packet, live=binary is not None)
    path = folder / "observations.json"
    _check(digest(path) == SCORES and path.read_bytes() == _json(report), "different answers")
    return report


def timings(folder=ROOT):
    jobs, expected, groups = study.workload(raw(folder))
    _check(sum(map(len, groups.values())) == len(jobs) == read(folder / "observations.json")["targets"],
           "different workload")
    reports = {}
    with TemporaryDirectory() as scratch:
        for host in HOSTS:
            path = Path(scratch) / (host + ".json")
            path.write_bytes(gzip.decompress((folder / (host + ".json.gz")).read_bytes()))
            reports[host] = study.TIMER.summarize(path, jobs, expected, ENGINE, groups)
    return reports


_SELECTOR_SHA = "ea65cb38f74c379b1578021235b9eacfec10cd390405343c7aa2cb5b0cb779fb"
_ENGINE_SHA = "2bf1ab10c606d30cf9dfdf6320c5c326358b3009650f48e06096c26545a19d00"
_WALK = r"""
def _walk_sql():
    import ctypes
    import json
    import sys
    from tree_sitter import Language, Parser
    library = ctypes.CDLL(sys.argv[1])
    make = library.tree_sitter_sql
    make.argtypes = ()
    make.restype = ctypes.c_void_p
    capsule = ctypes.pythonapi.PyCapsule_New
    capsule.argtypes = (ctypes.c_void_p, ctypes.c_char_p, ctypes.c_void_p)
    capsule.restype = ctypes.py_object
    handle = capsule(make(), b"tree_sitter.Language", None)
    parser = Parser(Language(handle))
    locations = {}
    for key, text in json.loads(sys.stdin.buffer.read()).items():
        pending = [parser.parse(text.encode()).root_node]
        spans = []
        while pending:
            n = pending.pop()
            if n.type == "term":
                spans.append(n.byte_range)
            pending.extend(n.named_children)
        locations[key] = sorted(spans)
    print(json.dumps(locations))
_walk_sql()
"""


def selector_terms(cases):
    """Walk the locator's pinned grammar in an isolated Python process."""
    import subprocess
    import sys
    from tempfile import TemporaryDirectory
    from evaluation.cwe import grammars
    with TemporaryDirectory() as tmp:
        grammars.arguments("sql", Path(tmp))
        # Only load the verified upstream parser, never an input library.
        job = [sys.executable, "-I", "-B", "-X", "utf8", "-c", _WALK, str(Path(tmp) / "grammar.so")]
        sources = {c["id"]: c["source"] for c in cases}
        run = subprocess.run(job, input=_json(sources), stdout=subprocess.PIPE,
                             check=True, timeout=60)
        return json.loads(run.stdout)


def audited(packet, *, live=False):
    """Keep the original failed cross-grammar check visible. Never repair a span."""
    cases = study.boards()
    actual, alternative = packet["anchors"], study._points(cases)
    _check(set(packet) == {"anchors", "answers"} and actual.keys() == alternative.keys(),
           "incomplete position record")
    _check(sha256(_json(actual)).hexdigest() == _SELECTOR_SHA and
           sha256(_json(alternative)).hexdigest() == _ENGINE_SHA, "different term inventory")
    if live:
        _check(_json(selector_terms(cases)) == _json(actual), "selector does not reproduce")
    changed = {k: dict(locator=actual[k], solver=alternative[k])
               for k in actual if actual[k] != alternative[k]}
    audit = dict(selectorTermsSha256=_SELECTOR_SHA, solverTermsSha256=_ENGINE_SHA,
                 sameTermInventory=not changed, differences=changed)
    if not changed:
        return dict(study._score(cases, packet), locatorAudit=audit)
    # Report what the actual locator selected using the original grading
    # function. Do not replace the frozen cross-grammar check in tint_probe.
    selected = {c["id"] for c in cases if study.palette_probe._hit(c, actual)}
    replies = packet["answers"]
    _check(set(replies) == selected, "different selections")
    arms = study.tint_grading.ARMS
    observed = {arm: {} for arm in arms}
    for c in cases:
        key = c["id"]
        if key in replies:
            for arm, row in zip(arms, replies[key], strict=True):
                if row["reason"] in {"invalid_source", "invalid_input"}:
                    # The general classroom validator predates both failure
                    # channels. Preserve them verbatim for the frozen grader.
                    _check(set(row) == {"reason", "diagnostics", "answer"} and row["answer"] is None
                           and type(row["diagnostics"]) is list and row["diagnostics"]
                           and all(type(x) is str and x for x in row["diagnostics"]),
                           "missing parse or input diagnostic")
                    observed[arm][key] = dict(reason=row["reason"])
                else:
                    observed[arm][key] = study._observe(c, row, arm)
    return dict(study.tint_grading.grade(cases, selected, observed), locatorAudit=audit,
                positions=sum(map(len, actual.values())), targets=len(selected))
