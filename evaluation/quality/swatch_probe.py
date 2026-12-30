"""Compare opt-in projections on inert Java exercises and a fixed teaching archive."""
from hashlib import sha256

from jstring import Inspector, Request
from . import brush_study, chalk_probe, swatch_cost as cost, swatch_sources as sources
from .brush_probe import ARMS, FINITE, locator
from .replay import _check, _json
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "swatch"
REGISTERED = "43f513768451c5da8e917600cd4c5fe68a6fcd03f435a57edd24357f96ec9680"
GENERATOR = "db55a03edd3181f991cff8536e844bee8e8397bc11d97126479adf4e3f301b24"


def boards():
    from . import swatch_cases
    record = HERE / "results" / "swatch_cases" / "registration.json"
    _check(digest(record) == REGISTERED and digest(HERE / "swatch_cases.py") == GENERATOR
           and read(record) == swatch_cases.registration(), "changed registration")
    cases = swatch_cases.frozen()
    _check(len(cases) == len({c["id"] for c in cases}) == 84 and
           sum(c["group"] == "regular" for c in cases) == 72, "different cohort")
    return cases


def _files(row, consumer):
    data = {consumer: row["source"]}
    for source in [*row["providers"], *row["parents"]]:
        _check(source["file"] not in data, "repeated source")
        data[source["file"]] = source["source"]
    return data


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
    chalk_probe.prior.branch_study.original.rule_docs("java")
    result = {}
    for group, rows in (("primary", {c["id"]: c for c in boards()}), ("public", sources.sources(archive))):
        anchors = locator.locate(binary, "java", {k: row["source"].encode() for k, row in rows.items()})
        if group == "primary":
            for key, loc in anchors.items():
                loc["file"] = rows[key]["file"]
        result[group] = _capture(rows, anchors, baseline=baseline)
    return result


def legacy(packet):
    return {group: {k: data[k] for k in ("anchors", "manifest", "before")} for group, data in packet.items()}


def _check_links(data):
    anchors, manifest = data["anchors"], data["manifest"]
    _check(set(data) == {"manifest", "anchors", *ARMS} and anchors.keys() == manifest.keys(),
           "missing class inventory")
    connected = evidence = 0
    for key, loc in anchors.items():
        bindings = manifest[key]
        expected = [(role, row["file"], row["start"], row["end"])
                    for role in ("provider", "parent") for row in bindings[role + "s"]]
        classes = {row["file"] for row in bindings["providers"]}
        for arm in ARMS:
            for reply in data[arm][key]:
                if reply["reason"] != "solved":
                    continue
                f = reply["answer"]["facts"][FINITE]
                actual = [(r["role"], r["file"], r["byteOffset"]["start"], r["byteOffset"]["end"])
                          for r in f.get("boundClasses", [])]
                _check(actual == (expected if arm == "after" else []), "different class anchors")
                connected += bool(actual)
                for row in f["evidence"]:
                    if row["file"] != loc["file"]:
                        _check(row["file"] in classes and arm == "after" and row["role"] == "constant field",
                               "unexpected external evidence")
                        evidence += 1
    return dict(solvedWithClasses=connected, fields=evidence)


def _plain(data):
    return {k: data[k] for k in ("anchors", *ARMS)}


def _primary(cases, data):
    rows = {r["id"]: r for r in cases}
    _check(_json(sources.manifest(rows)) == _json(data["manifest"]), "changed class locations")
    ordinary = [{k: v for k, v in r.items() if k != "parents"} for r in cases]
    return dict(links=_check_links(data), **chalk_probe._score(ordinary, _plain(data), (84, 72)))


def _public(data):
    old = brush_study.raw()["B"]["public"]
    _check(_json(data["anchors"]) == _json(old["anchors"]) and _json(data["before"]) == _json(old["after"]),
           "different public anchors or old choices")
    new = dict(anchors=data["anchors"], before=old["before"], after=data["after"])
    first = chalk_probe.prior._public(old)["after"]
    current = chalk_probe.prior._public(new)["after"]
    regressions = {}
    for kind in (FINITE, "combined"):
        changes = []
        for a, b in zip(first[kind]["records"], current[kind]["records"], strict=True):
            _check(all(a[f] == b[f] for f in ("id", "label", "group", "selected")), "changed method")
            if bool(a["retained"]) == a["label"] != bool(b["retained"]):
                changes.append(a["id"])
        regressions[kind] = changes
    return dict(links=_check_links(data), sites=chalk_probe.prior._sites(_plain(data)),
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
    rows = dict(primary={c["id"]: c for c in boards()}, public=sources.sources(archive))
    result = {}
    for job in jobs:
        group, key = job["id"].split("/", 1)
        result[job["id"]] = _files(rows[group][key.rsplit("/", 1)[0]], job["file"])
    return result
