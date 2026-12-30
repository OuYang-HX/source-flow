"""Raw observations and workload definition for the fixed, inert Java classroom panels."""
from __future__ import annotations

import gzip
from hashlib import sha256
import json

from jstring import Inspector, Request
from . import assertion_study as original, branch_cases, branch_cost, condition_cases, lesson_probe as probe
from .branch_grading import LOCAL, FINITE
from .replay import _check, _json
from .scaling import digest, read

ROOT = original.ROOT.parent / "branches"
REGISTER = ROOT.parent / "branch_cases" / "registration.json"
REGISTERED = "b7bf61574c6dc9ddaa2667ce1c7b27ce396f86ca686d54305fb347304e610afa"
ENGINE = "39915540bf87c3518185008fe259e59edb36150f1ea1154a9a57ab894c8e6014"
PREVIOUS = "1a6a017c8d1314791e15d4b94c7756d10e6b0c53de329c5c2eca9ee4f6668802"


def boards():
    _check(digest(REGISTER) == REGISTERED and read(REGISTER) == branch_cases.registration(),
           "changed primary registration")
    _check(digest(original.BOARD) == original.BOARD_SHA and read(original.BOARD) == condition_cases.frozen(),
           "changed control set")
    return {"primary": branch_cases.frozen(),
            "independent": [c for c in condition_cases.frozen() if c["language"] == "java"],
            "demo": [c for c in condition_cases.fixtures() if c["language"] == "java"]}


def inputs(archive):
    original.rule_docs("java")
    _check(digest(probe.REGISTER) == probe.REGISTERED, "changed public registration")
    result = {k: {r["id"]: r["source"].encode() for r in rows} for k, rows in boards().items()}
    result["public"] = probe.sources(archive)
    return result


def _measure(texts, binary, names):
    anchors = probe.locate(binary, "java", texts)
    return dict(anchors=anchors, **{name: probe.decide(texts, anchors, name) for name in names})


def _reverse(texts, name, packet):
    for key, source in reversed(texts.items()):
        loc = packet["anchors"][key]
        file = loc["file"]
        queries = [Request(file, *span, name) for span in loc["assertions"]]
        view = Inspector({file: source})
        answers = list(reversed([r.to_dict() for r in view.decide_many(queries[::-1])]))
        _check(answers == packet[name][key] == [view.decide(r).to_dict() for r in queries],
               "reverse or individual result changed")


def save(path, data):
    raw = _json(data)
    with path.open("xb") as stream:
        stream.write(gzip.compress(raw, mtime=0))
    return sha256(raw).hexdigest()


def load(path, key):
    raw = gzip.decompress(path.read_bytes())
    packet = json.loads(raw)
    _check(sha256(raw).hexdigest() == key and raw == _json(packet), "changed raw answers")
    return packet


def collect(folder, *, binary, archive, previous=False):
    engine = PREVIOUS if previous else ENGINE
    _check(branch_cost.engine_digest() == engine, "unexpected engine")
    sets = inputs(archive)
    names = (LOCAL,) if previous else (LOCAL, FINITE)
    result = {k: _measure(texts, binary, names) for k, texts in sets.items()}
    name = "previous" if previous else "first"
    folder.mkdir(exist_ok=True)
    key = save(folder / (name + ".json.gz"), result)
    for group, texts in reversed(sets.items()):
        for fact in reversed(names):
            _reverse(texts, fact, result[group])
    _check(branch_cost.engine_digest() == engine, "changed engine")
    return key


def baseline(first, earlier):
    _check(set(first) == set(earlier) == {"primary", "independent", "demo", "public"}, "changed panels")
    for group, packet in first.items():
        old = {k: packet[k] for k in ("anchors", LOCAL)}
        _check(_json(old) == _json(earlier[group]), "old interface changed")
        if group == "primary":
            continue
        fname = "public.json" if group == "public" else group + "-java.json"
        path = original.ROOT / fname
        _check(digest(path) == original.FIRST[fname], "earlier answers changed")
        archived = read(path)
        _check(all(_json(archived[k]) == _json(v) for k, v in old.items()), "prior answers changed")


def replay(first, *, binary, archive):
    for group, texts in inputs(archive).items():
        actual = _measure(texts, binary, (LOCAL, FINITE))
        _check(_json(actual) == _json(first[group]), "changed live observation")
        for fact in (LOCAL, FINITE):
            _reverse(texts, fact, actual)


def workload(first, group):
    """Select primary targets and public sites without conditioning on answers."""
    packet = first[group]
    _check(group in {"primary", "public"}, "unexpected cost group")
    if group == "primary":
        chosen = [(c["id"], [c["start"], c["end"]]) for c in boards()[group]]
    else:
        chosen = [(k, point) for k, loc in sorted(packet["anchors"].items()) for point in loc["assertions"]]
    expected = {}
    jobs = []
    for k, p in chosen:
        loc = packet["anchors"][k]
        if p not in loc["assertions"]:
            continue
        index = loc["assertions"].index(p)
        key = f"{group}:{k}/{index}"
        jobs.append(dict(id=key, file=loc["file"], index=k, sourceSha256=loc["sha256"], start=p[0], end=p[1]))
        expected[key] = {name: packet[name][k][index] for name in (LOCAL, FINITE)}
    return jobs, expected


def timed(first, folder, archive):
    sets = inputs(archive)
    results = {}
    for group in ("primary", "public"):
        jobs, expected = workload(first, group)
        for row in jobs:
            data = sets[group][row.pop("index")]
            _check(sha256(data).hexdigest() == row.pop("sourceSha256"), "timing fixture changed")
            row["source"] = data.decode("utf-8")
        path = folder / (group + ".json")
        branch_cost.measure(path, jobs)
        results[group] = branch_cost.summarize(path, jobs, expected, ENGINE)
    return results
