"""Separate the original named-column score from explicit wildcard endpoints."""
import argparse
import json
from pathlib import Path
from time import perf_counter_ns

from . import lineage_windows as window
from .replay import _check, _json
from .scaling import HERE, digest, read

prior = window.prior
base = prior.base
ROOT = HERE / "results" / "row_lineage"


def registration():
    return dict(overlay=digest(Path(__file__)), policy=prior.registration(),
                columns=digest(window.ROOT / "answers.json"))


def _wildcards(data, fact):
    def name(point):
        span = point["byteOffset"]
        return data[span["start"]:span["end"]].decode().lower()

    result = set()
    target = name(fact["target"]) if fact.get("target") else ""
    for output in fact["outputs"]:
        for row in output.get("rowSets", []):
            _check(row["kind"] == "count-all" and name(row["site"]) == "*", "expected an explicit wildcard")
            for table in row["tables"]:
                result.add(base._hash([name(table), name(row["site"]), target, name(output["label"])]))
    return sorted(result)


def compare(rows):
    window.observations()
    earlier = read(window.ROOT / "answers.json")
    packet = dict(prior.seed(), answers=earlier)
    named, extra = {}, {}
    _check(rows.keys() == earlier.keys(), "different selected records")
    for key, row in rows.items():
        answer = row["columns"]
        additions = row["wildcards"]
        _check(isinstance(additions, list) and sorted(set(additions)) == additions
               and (not additions or answer["status"] == "solved"), "partial row marker")
        named[key] = answer
        extra[key] = dict(answer, actual=sorted(set(answer["actual"]) | set(additions)))
    return dict(columns=prior.compare(packet, named), withMarkers=prior.compare(packet, extra),
                changedColumns=sum(answer != earlier[key] for key, answer in named.items()),
                markerSets=sum(bool(row["wildcards"]) for row in rows.values()))


def capture(folder, dest):
    packet = prior.seed()
    rows, files = base.roster(folder)
    _check(rows == packet["roster"], "changed public inputs")
    answers = {}
    start = perf_counter_ns()
    for name, (key, sql, _) in files.items():
        loc = base._pick(packet["hits"][name])
        data = sql.encode()
        status, fact = "unlocated", None
        if loc:
            response = base.Inspector({name: data}).decide(base.Request(name, *loc, base.FACT)).to_dict()
            status = response["reason"]
            _check(status in base._DECISIONS, "unknown status")
            if status == "solved":
                fact = response["answer"]["facts"][base.FACT]
        col = dict(status=status, actual=base.endpoints(data, fact) if fact else [])
        answers[key] = dict(columns=col, wildcards=_wildcards(data, fact) if fact else [])
    elapsed = perf_counter_ns()-start
    checks = dict(registration=registration(), engine=base.engine_digest(), receipt=base._hash(answers),
                  scores=compare(answers), timesNs=dict(evaluate=elapsed))
    dest.mkdir(parents=True, exist_ok=False)
    (dest / "answers.json").write_bytes(_json(answers))
    (dest / "checks.json").write_bytes(_json(checks))


def observations(folder=ROOT):
    packet, record = read(folder / "answers.json"), read(folder / "checks.json")
    _check(registration() == record["registration"] and base._hash(packet) == record["receipt"],
           "changed inputs or answers")
    scores = compare(packet)
    _check(scores == record["scores"], "changed score")
    return scores


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixtures", type=Path)
    parser.add_argument("--capture", type=Path)
    parser.add_argument("--verify", type=Path, default=ROOT)
    args = parser.parse_args()
    if args.capture:
        _check(args.fixtures, "missing registered directory")
        capture(args.fixtures, args.capture)
    print(json.dumps(observations(args.capture or args.verify), sort_keys=True))
