"""Conditional indexed reference relations on hand labels and the seen public replay."""
import argparse
from collections import Counter
import json
from pathlib import Path
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from jstring import Inspector, Request
from . import atlas, branch_probe, indexed_cases, local_identity, object_paths as previous, pointer_bench as pb
from .replay import _check
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "indexed"
OLD = "cd0b5d4a8c1e46f108bbba0da41ef51b179dee86ec6f47b6a54a97400dfdacec"
OPTIONS = dict(storage="indexed")
FACT = "object_paths"


def register():
    return dict(cases=atlas._hash(indexed_cases.cases()), options=OPTIONS,
                sources=pb.INPUT_HASH, inventory=pb.INVENTORY_HASH, prior=OLD,
                scripts={p.name: digest(p) for p in map(Path, (__file__, indexed_cases.__file__, pb.__file__,
                                                              previous.__file__, local_identity.__file__))})


def observe(files, file, span, options):
    return Inspector(files).decide(Request(file, *span, FACT, options)).to_dict()


def _fact(answer):
    f = answer["answer"]["facts"][FACT]
    # Legacy object_paths predates typed abstentions. Only an untyped,
    # incomplete default fact may carry that public indeterminate reason.
    legacy = "status" not in f and "storage" not in f and answer["reason"] == "indeterminate"
    _check((legacy or answer["reason"] in ("solved", "unsupported", "exhausted"))
           and (answer["reason"] == "solved") == f["complete"], "bad decision")
    return f


def _teaching(c, f):
    if not f["complete"]:
        return "unknown", None
    variables = f["variables"]
    left, right = [next(i for i, v in enumerate(variables) if v["name"] == n and v["visible"])
                   for n in ("left", "right")]
    ids = {variables[i]["id"] for i in (left, right)}
    pair, = [p for p in f["pairs"] if {p["left"], p["right"]} == ids]
    if pair["relation"] == "unknown":
        return "unknown", None
    _check([p["mask"] for p in f["paths"]] == [0, 1] and all(
        p["objects"][i] is not None for p in f["paths"] for i in (left, right)), "missing input row")
    equal = [p["mask"] for p in f["paths"] if p["objects"][left] == p["objects"][right]]
    if f.get("storage") == "indexed":
        owned = {a["id"] for a in f["allocations"] if a.get("storage")}
        _check(owned and f["accesses"] and all(e["allocation"] in owned for e in f["accesses"]),
               "missing indexed allocation")
        _check(all(0 <= e["site"]["byteOffset"]["start"] < e["site"]["byteOffset"]["end"]
                   <= len(c["files"][e["site"]["file"]].encode()) for e in f["accesses"]), "invalid evidence")
    return pair["relation"], equal


def score(packet):
    inputs = indexed_cases.cases()
    _check(len(inputs) == 64 and packet["lessons"].keys() == {c["id"] for c in inputs}, "changed lessons")
    lessons = {}
    for c in inputs:
        for mode, answer in packet["lessons"][c["id"]].items():
            observed, rows = _teaching(c, _fact(answer))
            exact = observed == c["expected"] and rows == c["equalRows"]
            guard = c["expected"] == "unknown"
            outcome = ("protected" if exact else "guardFailures") if guard else (
                "exact" if exact else "unknown" if observed == "unknown" else "wrong")
            for group in ("total", c["family"], c["split"]):
                lessons.setdefault(mode, {}).setdefault(group, Counter())[outcome] += 1
    old = packet["prior"]
    reports = {int(k): v for k, v in old["reports"].items()}
    _check(previous._digest([old["rows"], reports]) == OLD and len(old["rows"]) == 74
           and len(reports) == 33 and sum(old["inapplicable"].values()) == 46, "changed baseline")
    public = packet["public"]
    _check(set(map(int, public)) == reports.keys(), "changed selected calls")
    counts, matrices = Counter(), {k: Counter() for k in ("prior", "indexed", "combined")}
    for row in old["rows"]:
        data = public[str(row["case"])]
        label = row["expected"]
        before = row["reconciled"]
        fact = _fact(data["answer"])
        after = local_identity.prediction(fact, data["target"], data["peers"][str(row["pair"])])
        combined = local_identity.combine(before, after)
        for m, value in zip(matrices, (before, after, combined), strict=True):
            matrices[m][f"{label}/{value}"] += 1
        counts.update(inputs=1, gained=int(before == "unknown" and combined == label),
                      lost=int(before == label and combined != label),
                      conflicts=int({before, after} == {"alias", "distinct"}),
                      wrong=int(combined in ("alias", "distinct") and combined != label),
                      unknown=int(combined == "unknown"))
    return dict(lessons=lessons, public=counts, matrices=matrices, inapplicable=old["inapplicable"])


def capture(folder, directory):
    files, inv = pb.verified(directory)
    old = previous.replay(directory)
    _check(old["responseSha256"] == OLD, "original replay changed")
    helpers = {k: files[k] for k in sorted(pb.HELPERS)}
    times = Counter()
    packet = dict(lessons={}, public={}, prior=dict(rows=old["rows"], inapplicable=old["inapplicable"],
                  reports={str(k): v for k, v in old["reports"].items()}))

    def run(name, *args):
        start = perf_counter_ns()
        answer = observe(*args)
        times[name] += perf_counter_ns() - start
        return answer

    for i, c in enumerate(indexed_cases.cases()):
        modes = [("default", None), ("indexed", OPTIONS)]
        packet["lessons"][c["id"]] = {
            m: run(m, c["files"], c["file"], (c["start"], c["end"]), option)
            for m, option in (modes if i % 2 else reversed(modes))}
    for i in sorted(old["reports"]):
        c = inv["cases"][i]
        file = c["file"]
        sources = {file: files[file], **helpers}
        indices = [row["pair"] for row in old["rows"] if row["case"] == i]
        peers = {str(k): c["peers"][k]["peer"] for k in indices}
        modes = [("ordinary", None), ("storage", OPTIONS)]
        answers = {m: run(m, sources, file, c["span"], option) for m, option in (
            modes if i % 2 else reversed(modes))}
        _check(_fact(answers["ordinary"]) == old["reports"][i], "changed public default")
        packet["public"][str(i)] = dict(target=c["target"], peers=peers, answer=answers["storage"])
    scores = score(packet)
    folder.mkdir(parents=True, exist_ok=False)
    atlas._save(folder / "checks.json", dict(engine=engine_digest(), registration=register(), timesNs=times,
                raw=branch_probe.save(folder / "replies.json.gz", packet), scores=atlas._hash(scores)))
    print(dict(scores["public"]), {k: dict(v["total"]) for k, v in scores["lessons"].items()})


def observations(folder=ROOT):
    checks = read(folder / "checks.json")
    _check(checks["registration"] == register(), "different sources or grading")
    packet = branch_probe.load(folder / "replies.json.gz", checks["raw"])
    result = score(packet)
    _check(atlas._hash(result) == checks["scores"], "changed replay")
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--capture", type=Path)
    cli.add_argument("--pointer", type=Path)
    cli.add_argument("--verify", type=Path, default=ROOT)
    args = cli.parse_args()
    if args.capture:
        if not args.pointer:
            cli.error("--capture requires a verified PointerBench directory")
        capture(args.capture, args.pointer)
    else:
        print(json.dumps(observations(args.verify), sort_keys=True))
