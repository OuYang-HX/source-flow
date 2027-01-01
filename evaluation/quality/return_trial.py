"""Post-baseline replay of Boolean procedures and the original IFSpec roster."""
import argparse
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from jstring import Inspector, Request
from jstring.structure import enclosing
from . import if_classroom as public, influence_cases, influence_study
from .replay import _check, _json
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "return_trial"


def _query(view, file, start, end, mask):
    fn = enclosing(view.evaluator.exact_node(file, start, end))
    q = Request(file, *fn.byte_range, "input_influence", dict(model="returns", mask=mask))
    d = view.decide(q).to_dict()
    _check(d["reason"] in ("solved", "unsupported", "exhausted"), "unexpected decision")
    return d["answer"]["facts"]["input_influence"]


def group():
    return {c["id"]: dict(c, group="truth") for c in influence_cases.cases() if c["language"] != "sql"}


def _school():
    rows = group()
    return {key: _query(Inspector({c["file"]: c["source"]}), c["file"], c["start"], c["end"], c["mask"])
            for key, c in rows.items()}


def _external(directory, baseline):
    cases, labels, skipped = public.verified(directory)
    _check(labels == baseline["labels"] and baseline["excluded"] == skipped, "different roster")
    result = {}
    for key, (sources, policy) in cases.items():
        row = baseline["answers"][key]
        if row["status"] != "located" or set(policy["types"]) != {"boolean"}:
            continue
        view = Inspector(sources)
        file, anchors = public._entry(view, sources, policy)
        _check([list(r) for r in anchors] == row["returns"], "changed return position")
        result[key] = _query(view, file, *anchors[0], policy["inputMask"])
    return result


def registration():
    files = [Path(__file__), Path(influence_cases.__file__), Path(influence_study.__file__),
             Path(public.__file__), public.ROOT / "observations.json", public.ROOT / "checks.json"]
    return dict(inputs={f.name: digest(f) for f in files}, cases=public._sha(group()))


def score(packet, base):
    rows = group()
    _check(len(rows) == 140 and rows.keys() == packet["school"].keys(), "missing procedure answers")
    totals = Counter()
    for key, c in rows.items():
        f = packet["school"][key]
        if c["expected"] == "unknown":
            totals["guards" if f["comparison"] == "unknown" else "guardFailures"] += 1
        elif f["comparison"] == "unknown":
            totals["unknown"] += 1
        elif c["expected"] == f["comparison"] and influence_study._witness(c, f):
            totals["exact"] += 1
        else:
            totals["wrong"] += 1
    observations = {}
    for k, row in base["answers"].items():
        updated = dict(row, decisions={})
        if row["status"] == "located":
            status = row["decisions"]["conditions"]["comparison"]
            if k in packet["external"]:
                data = packet["external"][k]
                if data["complete"]:
                    _check(data["scope"] == "procedure" and data["rows"] == data["reached"]
                           and data["comparison"] in {"stable", "changes"}, "partial return")
                    status = "absent" if data["comparison"] == "stable" else "present"
            updated["decisions"]["combined"] = dict(comparison=status)
        observations[k] = updated
    return dict(school=totals, attempted=len(packet["external"]),
                external=public.score(base["labels"], observations, ("combined",))["combined"])


def capture(directory, folder):
    public.observations()
    base = read(public.ROOT / "observations.json")
    start = perf_counter_ns()
    school = _school()
    mid = perf_counter_ns()
    external = _external(directory, base)
    end = perf_counter_ns()
    packet = dict(school=school, external=external)
    checks = dict(registration=registration(), engine=engine_digest(), scores=score(packet, base),
                  receipt=sha256(_json(packet)).hexdigest(), timesNs=dict(school=mid-start, external=end-mid))
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "answers.json.gz").write_bytes(gzip.compress(_json(packet), mtime=0))
    (folder / "checks.json").write_bytes(_json(checks))


def observations(folder=ROOT):
    public.observations()
    base = read(public.ROOT / "observations.json")
    checks = read(folder / "checks.json")
    raw = gzip.decompress((folder / "answers.json.gz").read_bytes())
    _check(sha256(raw).hexdigest() == checks["receipt"] and checks["registration"] == registration(),
           "changed return study")
    result = score(json.loads(raw), base)
    _check(checks["scores"] == result, "changed grading")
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
