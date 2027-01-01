"""Replay actual question pages without duplicating frozen graphs or locator output."""
import argparse
from collections import Counter
import json
from pathlib import Path
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from jstring.review import review
from jstring.review_context import context_json
from . import atlas, branch_probe, context_study as previous, measure_study as metric
from .replay import _check
from .scaling import HERE, read, digest

ROOT = HERE / "results" / "context_queue"
SOURCE = "7a15d653744cadecba630a811c7dedf7a27b765e676af23e125a10511ad7485a"
QUEUE = "call-contexts"


def archived():
    packet = branch_probe.load(previous.ROOT / "replies.json.gz", SOURCE)
    _check(atlas._hash(previous.score(packet)) == read(previous.ROOT / "checks.json")["scores"],
           "different source grading")
    return packet["answers"]


def produce(c):
    path, source = c["file"], c["source"].encode()
    start, end = c["start"], c["end"]
    hit = dict(text=source[start:end].decode(), file=path, ruleId=previous.call_panel.label(c),
               range=dict(byteOffset=dict(start=start, end=end)))
    return review(None, {path: source}, [hit], facts=c["fact"], whole_match=True, contract=c["options"])


def collect():
    before = archived()
    data, times = {}, Counter()
    for k, c in previous.tasks().items():
        start = perf_counter_ns()
        report = produce(c)
        first = perf_counter_ns()
        plain = context_json(report)
        second = perf_counter_ns()
        filtered = context_json(report, queue=QUEUE)
        last = perf_counter_ns()
        times.update(review=first-start, plain=second-first, queue=last-second)
        record, = report["items"]
        # Reuse *only* after comparing the newly generated report to the
        # archived solver response, including every evidence coordinate.
        facts = record["after"].pop("facts")
        _check(facts == before[k]["answer"]["facts"], "route evidence changed")
        data[k] = dict(report=report, plain=len(plain), size=len(filtered), queue=json.loads(filtered)["queue"])
    return data, times


def score(data):
    rows, before = previous.tasks(), archived()
    _check(data.keys() == before.keys() == rows.keys(), "changed denominator")

    def rate(k, c):
        saved = data[k]
        report = saved["report"]
        record, = report["items"]
        side = record["after"]
        _check("facts" not in side and side["byteOffset"] == dict(start=c["start"], end=c["end"]),
               "changed location")
        merged = dict(report, items=[dict(record, after=dict(side, facts=before[k]["answer"]["facts"]))])
        a, b = context_json(merged), context_json(merged, queue=QUEUE)
        plain, filtered = json.loads(a), json.loads(b)
        question = filtered["queue"]
        sent = bool(filtered["items"])
        _check(question == saved["queue"] and len(a) == saved["plain"] and len(b) == saved["size"]
               and plain["summary"] == filtered["summary"] == merged["summary"]
               and not filtered["omitted"] and not plain["omitted"] and len(plain["items"]) == 1
               and question["selected"] == int(sent) and question["deferred"] == int(not sent)
               and (not sent or plain["items"] == filtered["items"]), "different pages or votes")
        count = Counter(inputs=1, kept=int(sent), plainBytes=len(a), queueBytes=len(b),
                        nonemptyBytes=len(b) if sent else 0)
        if c["group"] == "regular":
            count[metric._matrix(c["expected"] == "present", sent)] += 1
        else:
            count.update(guards=1, guardFailures=int(not sent))
        count.update({"kept_" + r: n for r, n in question["retainedByReason"].items()})
        return count
    return metric._summarize(rows, rate)


def capture(folder):
    folder.mkdir(parents=True, exist_ok=False)
    data, times = collect()
    result = score(data)
    atlas._save(folder / "checks.json", dict(engine=engine_digest(), source=SOURCE, script=digest(Path(__file__)),
                timesNs=times, raw=branch_probe.save(folder / "pages.json.gz", data), scores=atlas._hash(result)))
    print(dict(result["total"]))


def observations(folder=ROOT):
    checks = read(folder / "checks.json")
    _check(checks["script"] == digest(Path(__file__)) and checks["source"] == SOURCE, "changed protocol")
    scores = score(branch_probe.load(folder / "pages.json.gz", checks["raw"]))
    _check(atlas._hash(scores) == checks["scores"], "changed queue scores")
    return scores


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path)
    parser.add_argument("--verify", type=Path, default=ROOT)
    args = parser.parse_args()
    if args.capture:
        capture(args.capture)
    else:
        print(json.dumps(observations(args.verify), sort_keys=True))
