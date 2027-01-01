"""Revisit the archived classroom declarations. No code, labels or names in solver options."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns

from evaluation.cwe import branch_trial
from evaluation.cwe.replay import engine_digest
from jstring import Inspector, Request
from . import atlas, branch_probe, lesson_study as prior
from .replay import _check
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "method_lessons"
FACT, OPTIONS = "routine_profile", dict(group="all")
ROLES = {193: ("inclusiveLimit",), 252: ("discardedCall",), 390: ("emptyCatch",),
         395: ("nullCatch",), 396: ("genericCatch",), 397: ("genericThrow", "genericThrows"),
         478: ("switchNoDefault",), 481: ("assignmentTest",), 483: ("unbraced",),
         484: ("switchFallthrough",), 486: ("classNameComparison",), 570: ("alwaysFalse",),
         571: ("alwaysTrue",), 584: ("returnInFinally",), 597: ("textIdentity",)}
OPEN = {n: "uncertainException" for n in (390,395,396,397,584)}
OPEN.update({n: "uncertainSwitch" for n in (478,484)})
OPEN.update({570: "uncertainCondition", 571: "uncertainCondition", 597: "uncertainText"})
EVALUATED = {tag for values in ROLES.values() for tag in values}
TAGS = (EVALUATED - {"alwaysTrue", "alwaysFalse"}) | set(OPEN.values()) | {"condition"}


def register():
    return dict(adapter=digest(Path(__file__)), selector=prior.POSITIONS, roster=prior.syntax._REGISTRATION,
                old=prior.RESULTS, labels=prior.SUMMARY, archive=prior.syntax._ARCHIVE,
                boolean=digest(Path(branch_trial.__file__)), fact=FACT, options=OPTIONS)


def _at(record, data):
    _check(sha256(data).hexdigest() == record["sha256"], "changed classroom bytes")
    # Index by a neutral source path. Do not pass any case or method metadata to the solver.
    path = "Lesson.java"
    start = perf_counter_ns()
    inspector = Inspector({path: data})
    requests = [Request(path, a, b, FACT, OPTIONS) for a,b in record["declarations"]]
    answers = [r.to_dict() for r in inspector.decide_many(requests)]
    profile_time = perf_counter_ns() - start
    profiles = []
    spans = []
    for (a,b), reply in zip(record["declarations"], answers, strict=True):
        status = reply["reason"]
        _check(status in ("solved","unsupported","exhausted","invalid_source"), "unexpected profile status")
        marks = []
        if status == "solved":
            f = reply["answer"]["facts"][FACT]
            _check(f["complete"] and not f["reasons"] and f["site"]["byteOffset"] == dict(start=a, end=b)
                   and f["group"] == OPTIONS["group"] and f["assumptions"], "unverified profile")
            for event in f["events"]:
                tag = event["tag"]
                _check(tag in TAGS, "unregistered observation")
                locs = []
                for point in [event["site"], *event["support"]]:
                    i,j = (point["byteOffset"][p] for p in ("start", "end"))
                    _check(a <= i < j <= b and point["line"] == data[:i].count(b"\n")+1
                           and data[i:j].decode().strip(), "profile outside its declaration")
                    locs.append([i,j])
                marks.append([tag, locs])
                if tag == "condition":
                    spans.append(tuple(locs[0]))
        profiles.append(dict(status=status, marks=marks))
    start = perf_counter_ns()
    # Reuse the original complete-boolean check for every method, with no case selection.
    table = {}
    if spans:
        observed = inspector.at_many(path, spans, facts="state,value")
        for (a,b), result in zip(spans, observed, strict=True):
            _check(result["byteOffset"] == dict(start=a, end=b), "wrong condition")
            literal = {b"true":"true", b"false":"false"}.get(data[a:b], "unknown")
            table[a,b] = branch_trial._decide(literal, result["facts"])["combined"]
    conditions_time = perf_counter_ns()-start
    for profile in profiles:
        profile["conditions"] = [table[tuple(loc[0])] for tag,loc in profile["marks"] if tag == "condition"]
    return profiles, Counter(profile=profile_time, predicates=conditions_time)


def baseline():
    prior.verify()
    selected = branch_probe.load(prior.ROOT/"scores.json.gz", prior.RESULTS)
    _check({c["cwe"] for c in selected} == set(ROLES), "different direct cohort")
    return {str(c["number"]): c for c in selected}


def _row(proof, a, b):
    marks, status, conditions = proof["marks"], proof["status"], proof["conditions"]
    _check(status in ("solved","unsupported","exhausted","invalid_source") and
           (status == "solved" or not marks and not conditions), "partial profile")
    for tag, points in marks:
        _check(tag in TAGS and points and all(a <= i < j <= b for i,j in points), "unverified observation")
    tags = Counter(tag for tag,_ in marks)
    _check(len(conditions) == tags["condition"], "missing boolean observation")
    for value in conditions:
        tags[{"unknown": "uncertainCondition", "true": "alwaysTrue", "false": "alwaysFalse"}[value]] += 1
    return tags


def score(answers):
    original = baseline()
    cases = {str(c["number"]): c for c in prior.packets()[0]["cases"]}
    _check(len(cases) == 395 and cases.keys() == answers.keys(), "different declarations")
    totals, methods = Counter(), []
    for key, record in cases.items():
        old = original.get(key)
        for index, (span, proof) in enumerate(zip(record["declarations"], answers[key], strict=True)):
            tags = _row(proof, *span)
            totals["declared"] += 1
            totals[proof["status"]] += 1
            totals["sites"] += len(proof["marks"])
            totals["conditions"] += tags["condition"]
            any_event = any(tags[t] for t in EVALUATED)
            totals["allMethodsWithEvents"] += int(any_event)
            if old is None:
                totals["outsideCohort"] += 1
                continue
            row = old["methods"][index]
            _check(row["method_index"] == index and span == [row["start_byte"],row["end_byte"]], "misaligned method")
            if row["label"] is None:
                totals["unlabelled"] += 1
                totals["unlabelledWithEvents"] += int(any_event)
                continue
            role = old["cwe"]
            direct = row["direct"]["combined"]
            evidence = any(tags[tag] for tag in ROLES[role])
            unknown = proof["status"] != "solved" or (not evidence and bool(tags[OPEN.get(role)]))
            methods.append(dict(positive=row["label"], split=old["split"], cwe=role, direct=direct,
                                evidence=evidence, unknown=unknown, added=direct or evidence,
                                review=direct or evidence or unknown, anyEvent=any_event,
                                anyReview=direct or any_event or proof["status"] != "solved" or
                                any(tags[k] for k in set(OPEN.values()))))
    _check(totals["declared"] == 1897 and len(methods) == 828 and sum(x["positive"] for x in methods) == 310,
           "changed number of observations")

    def view(rows):
        result = dict(n=len(rows), uncertain=sum(r["unknown"] for r in rows))
        for mode in ("direct","evidence","added","review","anyEvent","anyReview"):
            result[mode] = Counter(("tp" if row[mode] else "fn") if row["positive"] else
                                   ("fp" if row[mode] else "tn") for row in rows)
        return result

    overall = view(methods)
    _check(overall["direct"] == dict(tp=38, tn=518, fn=272), "changed direct baseline")
    return dict(totals=totals, overall=overall,
                splits={k:view([m for m in methods if m["split"] == k]) for k in ("calibration","held")},
                byRole={str(n):view([m for m in methods if m["cwe"] == n]) for n in sorted(ROLES)})


def capture(archive, folder):
    start = perf_counter_ns()
    source = prior.syntax._inputs(archive)
    times = Counter(inputs=perf_counter_ns()-start)
    replies = {}
    for record in prior.packets()[0]["cases"]:
        number = record["number"]
        ordinal, _, methods, data = source.pop(prior.runtime._name(number))
        _check(ordinal == number and record["declarations"] == [[m["start_byte"],m["end_byte"]] for m in methods],
               "changed method selection")
        results, elapsed = _at(record, data)
        replies[str(number)] = results
        times.update(elapsed)
    _check(not source, "missing classroom file")
    scores = score(replies)
    folder.mkdir(exist_ok=False, parents=True)
    atlas._save(folder/"checks.json", dict(engine=engine_digest(), registration=register(), timesNs=times,
                raw=branch_probe.save(folder/"replies.json.gz", replies), scores=scores))


def observations(folder=ROOT):
    stamp = read(folder/"checks.json")
    _check(stamp["registration"] == register(), "different classroom protocol")
    scorecard = score(branch_probe.load(folder/"replies.json.gz", stamp["raw"]))
    _check(stamp["scores"] == scorecard, "changed scoring")
    return scorecard


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--capture", type=Path)
    parser.add_argument("--verify", type=Path, default=ROOT)
    args = parser.parse_args()
    if args.capture:
        _check(args.archive, "missing classroom archive")
        capture(args.archive, args.capture)
    print(json.dumps(observations(args.capture or args.verify)["overall"], sort_keys=True))
