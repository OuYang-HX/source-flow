"""Replay the existing IFSpec return anchors without scanning or relabelling."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from jstring import Inspector, Request
from . import if_classroom as public, return_trial as prior
from .replay import _check, _json
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "if_indexed"
OPTIONS = dict(selection="return", conditions="definitions", storage="indexed", outputMask=1)


def registration():
    return dict(harness=digest(Path(__file__)), options=OPTIONS, anchors=digest(public.ROOT / "observations.json"),
                inputs=digest(public.ROOT / "checks.json"), base=digest(prior.ROOT / "checks.json"),
                finite=digest(prior.ROOT / "answers.json.gz"))


def _baseline():
    expected = prior.observations()["external"]
    base = read(public.ROOT / "observations.json")
    finite = json.loads(gzip.decompress((prior.ROOT / "answers.json.gz").read_bytes()))["external"]
    for key, row in base["answers"].items():
        if row["status"] != "located":
            continue
        value = row["decisions"]["conditions"]["comparison"]
        if key in finite and finite[key]["complete"]:
            value = "absent" if finite[key]["comparison"] == "stable" else "present"
        row["decisions"]["prior"] = dict(comparison=value)
    _check(public.score(base["labels"], base["answers"], ("prior",))["prior"] == expected, "changed baseline")
    return base


def observe(directory, base):
    cases, labels, excluded = public.verified(directory)
    _check(base["labels"] == labels and base["excluded"] == excluded, "different roster")
    answers = {}
    elapsed = 0
    for key, (sources, policy) in cases.items():
        row = base["answers"][key]
        if row["status"] != "located":
            continue
        view = Inspector(sources)
        file, anchors = public._entry(view, sources, policy)
        _check(list(map(list, anchors)) == row["returns"] and row["matched"] == len(anchors) == 1,
               "different anchor")
        contract = dict(OPTIONS, entry=policy["name"], inputMask=policy["inputMask"])
        request = Request(file, *anchors[0], "argument_dependency", contract)
        start = perf_counter_ns()
        reply = view.decide(request).to_dict()
        elapsed += perf_counter_ns() - start
        _check(reply["reason"] in {"solved", "unsupported", "exhausted"}, "unexpected error")
        answers[key] = reply["answer"]["facts"]["argument_dependency"]
    return answers, elapsed


def score(packet, base):
    rows = {}
    delta = Counter()
    _check(set(packet) == {k for k, v in base["answers"].items() if v["status"] == "located"},
           "missing or extra responses")
    for key, original in base["answers"].items():
        row = dict(original, decisions=dict(original["decisions"]))
        rows[key] = row
        if key not in packet:
            continue
        reply = packet[key]
        new = reply["comparison"]
        old = row["decisions"]["prior"]["comparison"]
        prev = row["decisions"]["conditions"]["comparison"]
        _check(new in {"present", "absent", "unknown"} and reply["complete"] == (new != "unknown"),
               "unexpected response")
        if reply["complete"]:
            a, b = row["returns"][0]
            _check(reply["site"]["byteOffset"] == dict(start=a, end=b)
                   and all(reply[k] == v for k, v in OPTIONS.items())
                   and len(reply["dependencies"]) == 1
                   and bool(reply["dependencies"][0] & reply["inputMask"]) == (new == "present"),
                   "wrong anchor or inconsistent answer")
        delta[prev + "/" + new] += 1
        # The exact finite results keep priority. Fill only unknown slots.
        row["decisions"]["indexed"] = dict(comparison=new)
        row["decisions"]["combined"] = dict(comparison=new if old == "unknown" else old)
    return dict(delta=delta, scores=public.score(base["labels"], rows, ("prior", "indexed", "combined")))


def capture(directory, folder):
    base = _baseline()
    start = perf_counter_ns()
    answers, elapsed = observe(directory, base)
    end = perf_counter_ns()
    checks = dict(engine=engine_digest(), registration=registration(), receipt=public._sha(answers),
                  result=score(answers, base), timesNs=dict(solve=elapsed, overall=end-start))
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "answers.json.gz").write_bytes(gzip.compress(_json(answers), mtime=0))
    (folder / "checks.json").write_bytes(_json(checks))


def observations(folder=ROOT):
    checks = read(folder / "checks.json")
    replies = json.loads(gzip.decompress((folder / "answers.json.gz").read_bytes()))
    _check(checks["receipt"] == public._sha(replies) and checks["registration"] == registration(),
           "changed indexed replay")
    result = score(replies, _baseline())
    _check(checks["result"] == result, "changed scoring")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path)
    parser.add_argument("--java-source", type=Path)
    parser.add_argument("--verify", type=Path, default=ROOT)
    args = parser.parse_args()
    if args.capture:
        if not args.java_source:
            parser.error("--capture requires --java-source")
        capture(args.java_source, args.capture)
    else:
        print(observations(args.verify))
