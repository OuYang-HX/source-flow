"""Offline accounting for every selected visit, raw cost pair and ordering variant."""
from __future__ import annotations

from hashlib import sha256
import json

from . import visit_probe as trial, visit_cost as cost, visit_rotations as rotating
from .replay import _check, _json
from .scaling import digest, read
from .visit_probe import ROOT, BASE

ENGINE = "de9d9a8b6f4148622677849d2c832ea61b483dd294e188cdcbf968844b95def7"
FIRST = "b568443024e6af18d001844947e2453783c492b54debb0f3988c81ee82f1ed6e"
COPY = "4c28429ee495e5d71746297af72557d2acc314ec5623a66a9b771c657711d6ea"
RAW = "9c9f078bf084f5ebbc059f8e36c0d7aa32000eba0c0a204294585cba3e4e174e"
OBSERVATIONS = "539ad9067eadff4fb645ec55c3ff1b61dd1d9fd414f3fdc2ffd3922d225bff93"
WORK = "3e35d2938d6a5cea76ac6b8b00bd767e6662d5a6f73dc1f62815918ce02493cb"
MANIFEST = "ec2095c641108cb808f4576ec7cdca5bb2c657484e3ca566ed38daa30bb400bd"
ANSWERS = "4b9823ba9d589e7a4e2506bb468a3856551d98ff10e666c863e180d46ab37908"
GROUPS = "69a199830bf4036611fac911951342a24ff35ade112466e21d29787217d36884"
HOSTS = ("linux-a", "linux-b", "windows")
VERSIONS = {"first": FIRST, "copy": COPY, "rotate": COPY}


def raw(folder=ROOT):
    return trial.prior.trial.load(folder / "answers.json.gz", RAW)


def evidence(folder=ROOT, *, binary=None):
    packet = raw(folder)
    if binary is not None:
        _check(_json(packet) == _json(trial.capture(binary)), "answer changed")
    scores, jobs, expected, _ = trial.check(packet)
    _check(digest(folder / "observations.json") == OBSERVATIONS
           and _json(scores) == _json(read(folder / "observations.json")), "changed scores")
    sites = sum(len(row["assertions"]) for row in packet["anchors"].values())
    _check(sites == 184 and len(jobs) == len(expected) == 124, "changed site counts")
    later = [c["id"] for c in trial.board() for row in c["outcomes"] or []
             if row["enabled"]["first"] == "pass" and row["enabled"]["failed"]]
    return dict(sites=sites, targets=len(jobs), scores=scores, laterRows=len(later),
                laterCases=len(set(later)))


def _offline(path, protocol, jobs, groups, hashes):
    entries = path.read_bytes()
    packet = json.loads(entries)
    _check(cost._compact(packet) == entries, "noncanonical timings")
    checksum = packet.pop("checksum")
    _check(checksum == cost._digest(packet), "timing checksum")
    rows = packet.pop("rows")
    rotated = protocol == "rotate"
    header = dict(version=1, fact="finite_assertions", pairs=24, jobsSha256=WORK,
                  answersSha256={"old": ANSWERS, "new": ANSWERS},
                  engineSha256={"old": BASE, "new": VERSIONS[protocol]})
    if rotated:
        header["protocol"] = "cyclic-floor-v1"
    _check(cost._compact(packet) == cost._compact(header), "different snapshots or workload")
    n = len(jobs)
    for row, (i, arm) in zip(rows, cost._schedule(), strict=True):
        _check(type(row["pair"]) is int and row.pop("pair") == i and row.pop("arm") == arm,
               "timing order")
        offset = i*n//24 if rotated else 0
        if rotated:
            _check(type(row["offset"]) is int and row.pop("offset") == offset, "rotation")
        _check(cost._samples(row, n) == (header["engineSha256"][arm], hashes[offset]),
               "different answer sequence")
        row["arm"] = arm
        if offset:
            for field in ("cold", "repeat"):
                values = row[field]
                row[field] = values[-offset:] + values[:-offset]
    locations = {job["id"]: k for k, job in enumerate(jobs)}
    _check(n == len(locations) == 358, "missing request")
    subsets = {"all": cost._group(rows, range(n))}
    for key, names in groups.items():
        subsets[key] = cost._group(rows, [locations[name] for name in names])
    return dict(header, jobs=n, rawSha256=sha256(entries).hexdigest(), groups=subsets)


def timings(folder=ROOT, *, archive=None):
    packet = raw(folder)
    jobs, expected, groups = trial.workload(packet, archive=archive)
    _check(cost._digest(jobs) == (WORK if archive is not None else MANIFEST)
           and cost._digest(groups) == GROUPS, "changed jobs, groups or order")
    ordered = [[j["id"], expected[j["id"]]] for j in jobs]
    _check(cost._digest(ordered) == ANSWERS, "changed expected decisions")
    # Pre-encode once. Each record is the same two-element JSON array in every order.
    parts = [cost._compact(row).rstrip(b"\n") for row in ordered]
    offsets = [i*len(parts)//24 for i in range(24)]
    hashes = {i: sha256(b"[" + b",".join(parts[i:] + parts[:i]) + b"]\n").hexdigest()
              for i in offsets}
    _check(hashes[0] == ANSWERS, "inconsistent order digest")
    summaries = {}
    for host in HOSTS:
        summaries[host] = {}
        for protocol, engine in VERSIONS.items():
            path = folder / f"{host}-{protocol}.json"
            result = _offline(path, protocol, jobs, groups, hashes)
            if archive is not None:
                driver = rotating if protocol == "rotate" else cost
                _check(result == driver.summarize(path, jobs, expected, BASE, engine, groups),
                       "live and offline timing summaries differ")
            summaries[host][protocol] = result
    return summaries
