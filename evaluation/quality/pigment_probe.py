"""Compare nonvirtual pure helpers on inert Java exercises and a fixed teaching archive."""
from hashlib import sha256

from jstring import Inspector, Request
from . import brush_probe, pigment_cost as cost, swatch_sources as sources, swatch_study
from .swatch_probe import _files, _plain
from .brush_probe import ARMS, FINITE, locator
from .replay import _check, _json
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "pigment"
REGISTERED = "72650d1f9a1b491bbab8b52b558aa3fbf5e0a39a90b038c0a799a117b0dbff52"
GENERATOR = "699f1dd0ee5ebcd84125be5c1771fe91ebf6eac382d88900f429243c697c4f19"


def boards():
    from . import pigment_cases
    record = HERE / "results" / "pigment_cases" / "registration.json"
    _check(digest(record) == REGISTERED and digest(HERE / "pigment_cases.py") == GENERATOR
           and read(record) == pigment_cases.registration(), "changed registration")
    cases = pigment_cases.frozen()
    _check(len(cases) == len({c["id"] for c in cases}) == 112 and
           sum(c["group"] == "regular" for c in cases) == 96, "different cohort")
    return cases


def _cards():
    return {c["id"]: dict(c, providers=[], parents=[]) for c in boards()}


def _capture(rows, anchors, *, baseline=False):
    arms = ARMS[:1] if baseline else ARMS
    result = {k: {} for k in arms}
    _check(rows.keys() == anchors.keys(), "different consumers")
    for key, row in rows.items():
        loc = anchors[key]
        file = loc["file"]
        _check(sha256(row["source"].encode()).hexdigest() == loc["sha256"], "wrong consumer")
        files = _files(row, file)
        queries = {k: [Request(file, *p, FINITE, cost.contract(row, k)) for p in loc["assertions"]] for k in arms}
        forward = Inspector(files)
        for arm in arms:
            result[arm][key] = [a.to_dict() for a in forward.decide_many(queries[arm])]
        reverse = Inspector(dict(reversed(files.items())))
        for arm in reversed(arms):
            other = [a.to_dict() for a in reverse.decide_many(queries[arm][::-1])][::-1]
            singles = [Inspector(files).decide(req).to_dict() for req in queries[arm]]
            _check(_json(result[arm][key]) == _json(other) == _json(singles), "different order")
    return dict(anchors=anchors, manifest=sources.manifest(rows), **result)


def capture(binary, archive, *, baseline=False):
    brush_probe.branch_study.original.rule_docs("java")
    result = {}
    for group, rows in (("primary", _cards()), ("public", sources.sources(archive))):
        anchors = locator.locate(binary, "java", {k: row["source"].encode() for k, row in rows.items()})
        if group == "primary":
            for key, loc in anchors.items():
                loc["file"] = rows[key]["file"]
        result[group] = _capture(rows, anchors, baseline=baseline)
    return result


def legacy(packet):
    return {group: {k: data[k] for k in ("anchors", "manifest", "before")} for group, data in packet.items()}


def _helpers(data):
    count = calls = 0
    for key, loc in data["anchors"].items():
        for arm in ARMS:
            for row in data[arm][key]:
                if row["reason"] != "solved":
                    continue
                facts = row["answer"]["facts"][FINITE]
                steps = [r for r in facts["evidence"] if r["role"] == "instance helper"]
                calls += bool(steps)
                for step in steps:
                    p = step["byteOffset"]
                    _check(arm == "after" and step["file"] == loc["file"]
                           and [p["start"], p["end"]] in loc["declarations"], "different helper")
                    count += 1
    return dict(positions=calls, declarations=count)


def _primary(cases, data):
    rows = {c["id"]: dict(c, providers=[], parents=[]) for c in cases}
    _check(_json(sources.manifest(rows)) == _json(data["manifest"]), "unexpected providers")
    report = brush_probe._primary(cases, _plain(data), inventory=(112, 96))
    return dict(helpers=_helpers(data), **report)


def _public(data):
    old = swatch_study.raw()["public"]
    for key in ("anchors", "manifest"):
        _check(_json(data[key]) == _json(old[key]), "different public inventory")
    _check(_json(data["before"]) == _json(old["after"]), "different public answers")
    original = brush_probe.branch_study.raw()["public"]
    latest = dict(anchors=data["anchors"], before=original[FINITE], after=data["after"])
    first = read(swatch_study.ROOT / "observations.json")["public"]["after"]
    _check(digest(swatch_study.ROOT / "observations.json") == swatch_study.SCORES, "different prior")
    current = brush_probe._public(latest)["after"]
    regressions = {}
    for kind in (FINITE, "combined"):
        changes = []
        for a, b in zip(first[kind]["records"], current[kind]["records"], strict=True):
            _check(all(a[f] == b[f] for f in ("id", "label", "group", "selected")), "changed method")
            if bool(a["retained"]) == a["label"] != bool(b["retained"]):
                changes.append(a["id"])
        regressions[kind] = changes
    return dict(helpers=_helpers(data), sites=brush_probe._sites(_plain(data)),
                before=first, after=current, regressions=regressions)


def score(packet):
    _check(set(packet) == {"primary", "public"}, "missing cohort")
    return dict(primary=_primary(boards(), packet["primary"]), public=_public(packet["public"]))


def workload(packet):
    cases = {r["id"]: r for r in boards()}
    jobs, expected, groups = [], {arm: {} for arm in ARMS}, {}
    for group in ("primary", "public"):
        data = packet[group]
        for key, loc in sorted(data["anchors"].items()):
            for index, (a, b) in enumerate(loc["assertions"]):
                if group == "primary" and (a, b) != (cases[key]["start"], cases[key]["end"]):
                    continue
                ident = f"{group}/{key}/{index}"
                job = dict(id=ident, file=loc["file"], start=a, end=b, sha256=loc["sha256"], **data["manifest"][key])
                jobs.append(job)
                for arm in ARMS:
                    expected[arm][ident] = data[arm][key][index]
                category = cases[key]["group"] if group == "primary" else (
                    "public-linked" if job["providers"] else "public-unlinked")
                for k in (group, category):
                    groups.setdefault(k, []).append(ident)
    return jobs, expected, groups


def files(jobs, archive):
    rows = dict(primary=_cards(), public=sources.sources(archive))
    result = {}
    for job in jobs:
        group, key = job["id"].split("/", 1)
        result[job["id"]] = _files(rows[group][key.rsplit("/", 1)[0]], job["file"])
    return result
