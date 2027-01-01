"""Compare local field tracking with direct helper effects on frozen IFSpec return anchors."""
import argparse
from collections import Counter
import json
from pathlib import Path
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from jstring import Inspector, Request
from . import atlas, branch_probe, if_indexed as prior
from .replay import _check
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "if_writes"
OPTIONS = dict(prior.OPTIONS, storage="fields")
MODES = dict(fields=OPTIONS, effects=dict(OPTIONS, writes="local"))


def registration():
    return dict(harness=digest(Path(__file__)), options=MODES, source=prior.registration(),
                answers=digest(prior.ROOT / "answers.json.gz"), receipt=digest(prior.ROOT / "checks.json"))


def reference():
    old = prior.observations()
    base = prior._baseline()
    packets = json.loads(prior.gzip.decompress((prior.ROOT / "answers.json.gz").read_bytes()))
    for k, reply in packets.items():
        row = base["answers"][k]["decisions"]
        fallback = row["prior"]["comparison"]
        row["before"] = dict(comparison=reply["comparison"] if fallback == "unknown" else fallback)
    _check(prior.public.score(base["labels"], base["answers"], ("before",))["before"] == old["scores"]["combined"],
           "changed previous counts")
    return base


def observe(directory, base):
    cases, labels, excluded = prior.public.verified(directory)
    _check(base["labels"] == labels and base["excluded"] == excluded, "different roster")
    replies, times = {}, Counter()
    for k, (sources, policy) in cases.items():
        row = base["answers"][k]
        if row["status"] != "located":
            continue
        file, anchors = prior.public._entry(Inspector(sources), sources, policy)
        _check(list(map(list, anchors)) == row["returns"] and row["matched"] == len(anchors) == 1,
               "different anchor")
        order = list(MODES)
        if len(replies) % 2:
            order.reverse()
        replies[k] = {}
        for mode in order:
            config = dict(MODES[mode], entry=policy["name"], inputMask=policy["inputMask"])
            request = Request(file, *anchors[0], "argument_dependency", config)
            start = perf_counter_ns()
            answer = Inspector(sources).decide(request).to_dict()
            times[mode] += perf_counter_ns()-start
            _check(answer["reason"] in ("solved", "unsupported", "exhausted"), "unexpected error")
            replies[k][mode] = answer["answer"]["facts"]["argument_dependency"]
    return replies, times


def score(packet, base):
    _check(set(packet) == {k for k,v in base["answers"].items() if v["status"] == "located"},
           "missing or extra responses")
    change, transitions, disagreements = Counter(), Counter(), Counter()
    for k, pair in packet.items():
        _check(pair.keys() == MODES.keys(), "unpaired return site")
        row = base["answers"][k]
        a, b = row["returns"][0]
        answers = row["decisions"]
        for mode, f in pair.items():
            answer = f["comparison"]
            known = answer != "unknown"
            _check(answer in {"present", "absent", "unknown"} and known == f["complete"]
                   and known == (f["status"] == "solved"), "missing uncertainty")
            if known:
                _check(f["site"]["byteOffset"] == dict(start=a, end=b)
                       and all(f[key] == value for key, value in MODES[mode].items())
                       and len(f["dependencies"]) == 1
                       and bool(f["dependencies"][0] & f["inputMask"]) == (answer == "present"),
                       "misaligned dependency evidence")
            answers[mode] = dict(comparison=answer)
        before, plain, new = (answers[t]["comparison"] for t in ("before", *MODES))
        change[plain + "/" + new] += 1
        for mode, value in (("before", before), ("fields", plain)):
            disagreements[mode] += int({value, new} == {"present", "absent"})
        # Keep finite semantic answers ahead of structural paths. Only
        # add a structural decision for a previously unknown site.
        combined = new if before == "unknown" else before
        answers["combined"] = dict(comparison=combined)
        transitions[before + "/" + combined] += 1
    return dict(change=change, transitions=transitions, disagreements=disagreements,
                scores=prior.public.score(base["labels"], base["answers"], ("before", *MODES, "combined")))


def capture(directory, folder):
    base = reference()
    packet, times = observe(directory, base)
    result = score(packet, base)
    folder.mkdir(exist_ok=False, parents=True)
    atlas._save(folder / "checks.json", dict(engine=engine_digest(), registration=registration(),
                timesNs=times, result=result, raw=branch_probe.save(folder / "replies.json.gz", packet)))
    print(result["change"], result["scores"]["combined"]["total"])


def observations(folder=ROOT):
    stamp = read(folder / "checks.json")
    _check(stamp["registration"] == registration(), "different anchor population or harness")
    result = score(branch_probe.load(folder / "replies.json.gz", stamp["raw"]), reference())
    _check(result == stamp["result"], "changed scoring")
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--capture", type=Path)
    p.add_argument("--java-source", type=Path)
    p.add_argument("--verify", type=Path, default=ROOT)
    args = p.parse_args()
    if args.capture:
        if not args.java_source:
            p.error("--capture requires --java-source")
        capture(args.java_source, args.capture)
    else:
        print(observations(args.verify))
