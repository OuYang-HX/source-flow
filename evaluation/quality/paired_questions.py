"""Fixed populations for paired, opt-in comparisons. Never import a subject program."""
from collections import Counter
from hashlib import sha256
from importlib import import_module
import json
import os
from unittest.mock import patch

from .replay import _check, _json
from .scaling import HERE, digest, read

SPLITS = ("calibration", "heldout")
ARMS = ("before", "after")


def identifiers(cases, binary):
    """Use the registered per-extension selectors only for languages in this batch."""
    from . import axis_probe as axis, finite_positions
    if binary is None:
        return axis._points(cases)
    extensions = {v: k for k, v in axis.EXTENSIONS.items()}
    names = {c["id"]: f"Drawing{n}.{extensions[c['language']]}" for n, c in enumerate(cases)}
    files = {names[c["id"]]: (None, c["source"], []) for c in cases}
    keys = {"read-" + extensions[c["language"]] for c in cases}
    rules = {key: axis.RULES[key] for key in sorted(keys)}
    with patch.dict(os.environ, AST_GREP=str(binary)):
        hits = finite_positions.collect(files, rules)
    return {key: [[start, end] for _, start, end in hits[name]] for key, name in names.items()}


def registered(name, hashes):
    path = HERE / "results" / (name + "_cases") / "registration.json"
    _check(digest(HERE / (name + "_cases.py")) == hashes["generator"] and
           digest(path) == hashes["registration"], "different generator or registration")
    module = import_module("." + name + "_cases", __package__)
    _check(_json(read(path)) == _json(module.registration()), "different registration data")
    rows = module.cases()
    raw = json.dumps(rows, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
    _check(sha256(raw.encode()).hexdigest() == hashes["cases"] and
           len(rows) == len({c["id"] for c in rows}) == hashes["size"], "different population")
    _check(all(c["split"] in SPLITS and c["group"] in ("regular", "protection") and
               type(c["inputs"]) is int and 1 <= c["inputs"] <= 4 for c in rows), "different domain")
    _check(len({(r["model"], r["family"]) for r in rows}) ==
           len({(r["model"], r["family"], r["split"]) for r in rows}), "family crosses partitions")
    return rows


def summary(rows, arms=ARMS):
    regular = [r for r in rows if r["group"] == "regular"]
    guards = [r for r in rows if r["group"] == "protection"]
    data = dict(regular=len(regular), protection=len(guards))
    for arm in arms:
        counts = Counter(r[arm]["outcome"] for r in regular)
        for r in regular:
            sent = r[arm]["sent"]
            counts[("T" if sent == r["positive"] else "F") + ("P" if sent else "N")] += 1
        counts["refused"] = sum(r[arm]["outcome"] == "refused" for r in guards)
        counts["guardFailures"] = len(guards) - counts["refused"]
        counts["pending"] = counts["TP"] + counts["FP"]
        data[arm] = {k: counts[k] for k in ("exact", "wrong", "missed", "unpaired", "unknown", "TP", "FP",
                                             "TN", "FN", "pending", "refused", "guardFailures")}
        _check(sum(counts[k] for k in ("exact", "wrong", "missed", "unpaired", "unknown")) == len(regular),
               "unclassified decision")
    data["regressions"] = sum(r["before"]["outcome"] in {"exact", "refused"} and
                              r["after"]["outcome"] != r["before"]["outcome"] for r in rows)
    return data


def report(cases, points, answers, observe, positive, arms=ARMS):
    records = []
    for c in cases:
        row = {k: c[k] for k in ("id", "family", "language", "model", "split", "group", "expected")}
        row["positive"] = positive(c)
        raw = answers.get(c["id"], [None] * len(arms))
        for arm, response in zip(arms, raw, strict=True):
            row[arm] = (dict(outcome="missed", sent=False) if c["id"] not in answers
                        else observe(c, response, arm, points[c["id"]]))
        records.append(row)

    def grouped(key):
        return {v: summary([r for r in records if r[key] == v], arms)
                for v in sorted({r[key] for r in records})}

    return dict(positions=sum(map(len, points.values())), targets=len(answers), records=records,
                total=summary(records, arms), splits=grouped("split"), languages=grouped("language"),
                models=grouped("model"))


def workload(cases, answers, job, *, first=0, last=1):
    jobs, expected, groups = [], dict(before={}, after={}), {}
    for c in cases:
        key = c["id"]
        if key in answers:
            jobs.append(job(c))
            expected["before"][key], expected["after"][key] = answers[key][first], answers[key][last]
            for group in (c["group"], c["split"], "model-" + c["model"], "lang-" + c["language"]):
                groups.setdefault(group, []).append(key)
    return jobs, expected, groups
