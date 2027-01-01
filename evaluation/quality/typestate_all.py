"""Replay ALL saved candidates per file, including calls without a reference label."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
from time import perf_counter_ns

from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from evaluation.cwe.replay import engine_digest
from . import atlas, branch_probe, typestate_study as study
from .replay import _check
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "typestate_all"


def inputs():
    study.observations()
    checks = read(study.ROOT / "checks.json")
    saved = branch_probe.load(study.ROOT / "replies.json.gz", checks["raw"])
    cases = study.tasks()
    files = study.calls.population(cases)
    _check(saved["hits"].keys() == files.keys(), "changed input files")
    pages = {}
    for name, (k, text, _) in files.items():
        c = cases[k]
        b = text.encode()
        records = []
        for rule, a, z in saved["hits"][name]:
            _check(0 <= a < z <= len(b) and rule == study.calls.label(c), "bad match")
            records.append(dict(file=c["file"], ruleId=rule, text=b[a:z].decode(),
                                range=dict(byteOffset=dict(start=a, end=z))))
        pages[k] = c, b, records, saved["answers"][k]["report"]["items"][0]["after"]
    return pages, dict(script=digest(Path(__file__)), source=checks["raw"], study=study.register())


def measure(pages):
    packets, samples = {}, defaultdict(list)
    for i in range(3):
        costs, batch = Counter(), {}
        for k, (c, raw, records, _) in pages.items():
            start = perf_counter_ns()
            report = review(None, {c["file"]: raw}, records, whole_match=True,
                            facts=c["fact"], contract=c["options"])
            a = perf_counter_ns()
            plain = context_json(report)
            b = perf_counter_ns()
            compact = context_json(report, queue=study.QUEUE)
            end = perf_counter_ns()
            costs.update(review=a-start, plain=b-a, queue=end-b)
            batch[k] = dict(report=report, plain=len(plain), compact=len(compact), queue=json.loads(compact)["queue"])
        for key, value in costs.items():
            samples[key].append(value)
        _check(i == 0 or packets == batch, "unstable replay")
        packets = batch
    return packets, dict(samples)


def _offset(span):
    return span["start"], span["end"]


def score(pages, packets):
    _check(packets.keys() == pages.keys(), "missing or extra pages")
    counts, decisions = defaultdict(Counter), {}
    for k, (c, _, records, target) in pages.items():
        obs = packets[k]
        report = obs["report"]
        selected, q = select(report, study.QUEUE)
        kept = {id(row) for row in selected}
        _check(not report["sourceErrors"] and not report["mappingLimited"]
               and q == obs["queue"] == json.loads(context_json(report, queue=study.QUEUE))["queue"]
               and q["pending"] == len(records) == len(report["items"])
               and q["selected"] == len(kept) and q["deferred"] == len(records) - len(kept)
               and len(context_json(report)) == obs["plain"]
               and len(context_json(report, queue=study.QUEUE)) == obs["compact"], "incomplete queue")
        counts["wire"].update(pages=1, plain=obs["plain"], compact=obs["compact"])
        expected = Counter((r["file"], r["ruleId"], _offset(r["range"]["byteOffset"])) for r in records)
        seen, labels = Counter(), 0
        for item in report["items"]:
            after = item["after"]
            span = _offset(after["byteOffset"])
            seen[item["file"], item["ruleId"], span] += 1
            _check(item["needsReview"] and span == _offset(after["matchByteOffset"]), "changed match")
            f = after["facts"][c["fact"]]
            comparison, status, pending = f["comparison"], f["status"], id(item) in kept
            if status == "solved":
                _check(f["complete"] and comparison in ("present", "absent") and
                       not f["reasons"] and f["assumptions"], "inconsistent answer")
            else:
                _check(status in ("unsupported", "exhausted") and not f["complete"]
                       and comparison == "unknown" and f["reasons"], "missing uncertainty")
            _check(pending == (comparison != "absent"), "queue changed the question")
            group = "unlabelled"
            if span == (c["start"], c["end"]):
                labels += 1
                group = "regular" if c["group"] == "regular" else "guards"
                _check(target == after, "labelled result differs from individual observation")
                if group == "regular":
                    _check(comparison == c["expected"] and study._witness(c, f), "failed state replay")
                else:
                    _check(comparison == "unknown" and pending, "guard dropped")
            for name in (group, "all"):
                counts[name].update(inputs=1, selected=int(pending), deferred=int(not pending))
                counts[name][status] += 1
                counts[name][comparison] += 1
            decisions[k, span] = (status, comparison, pending, atlas._hash({a:b for a,b in f.items() if a != "reasons"}))
        _check(seen == expected and all(n == 1 for n in seen.values()) and labels == 1, "changed population")
    return {k: dict(v) for k,v in counts.items()}, atlas._hash(sorted((k, *s, *v) for (k,s),v in decisions.items()))


def capture(folder, *, timings_only=False):
    pages, registration = inputs()
    packets, elapsed = measure(pages)
    counts, decisions = score(pages, packets)
    folder.mkdir(parents=True, exist_ok=False)
    raw = atlas._hash(packets) if timings_only else branch_probe.save(folder / "replies.json.gz", packets)
    atlas._save(folder / "checks.json", dict(engine=engine_digest(), registration=registration, raw=raw,
                timesNs=elapsed, counts=counts, decisions=decisions))
    print(counts["all"], elapsed)


def observations(folder):
    x = read(folder / "checks.json")
    pages, registration = inputs()
    _check(registration == x["registration"], "changed cases, script or selector")
    counts, decisions = score(pages, branch_probe.load(folder / "replies.json.gz", x["raw"]))
    _check(counts == x["counts"] and decisions == x["decisions"], "changed answers")
    return counts


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--capture", type=Path)
    mode.add_argument("--verify", type=Path)
    p.add_argument("--timings-only", action="store_true")
    a = p.parse_args()
    if a.capture:
        capture(a.capture, timings_only=a.timings_only)
    else:
        print(json.dumps(observations(a.verify), sort_keys=True))
