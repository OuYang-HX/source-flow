"""Score three call questions without inferring the intended roles from names."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from jstring import Inspector, Request
from . import (atlas, branch_probe, count_cases, finite_positions, measure_study as paired,
               operands_probe, role_cases)
from .replay import _check, _json
from .scaling import HERE, read, digest

ROOT = HERE / "results" / "role"
RULES = operands_probe._rules("motif")
SELECTOR = finite_positions.render(RULES)


def span(pair):
    return dict(start=pair[0], end=pair[1])


def contract(c):
    target = c["target"]
    name = c["source"].encode().index(b"draw(", *target)
    pairs = [dict(parameter=span(p), source=span(s))
             for p, s in zip(c["formals"], c["required"], strict=True)]
    return dict(target=dict(start=name, end=name + 4), pairs=pairs)


def panel():
    tasks = {}
    population = {}
    for fact, batch in (("arity", count_cases.cases()), ("argument_origins", role_cases.cases())):
        for c in batch:
            key = fact + "-" + c["id"]
            ext = c["file"].rsplit(".", 1)[1]
            tasks[key] = dict(c, fact=fact, options=None if fact == "arity" else contract(c))
            population[f"Page{len(tasks)}.{ext}"] = (key, c["source"], [["call-" + ext, c["start"], c["end"]]])
    _check(len(tasks) == len({c["source"] for c in tasks.values()}) == 160, "changed or duplicate inputs")
    return tasks, population


def register():
    paths = [Path(m.__file__) for m in (count_cases, role_cases, finite_positions, paired, operands_probe)]
    return dict(scripts={p.name: digest(p) for p in (Path(__file__), *paths)},
                cases=atlas._hash(panel()[0]), selector=sha256(SELECTOR).hexdigest())


def observe(c):
    view = Inspector({c["file"]: c["source"]})
    args = c["file"], c["start"], c["end"], c["fact"]
    req = Request(*args, c["options"]) if c["options"] else Request(*args)
    return view.decide(req).to_dict()


def interpret(c, reply):
    if reply is None:
        return None, False
    if reply["reason"] != "solved":
        _check(reply["diagnostics"] and reply["reason"] in ("unsupported", "exhausted", "indeterminate"),
               "unexpected error or ungraded selection")
        return "unknown", False
    outer = reply["answer"]
    key = c["fact"]
    _check(outer["file"] == c["file"] and outer["language"] == c["language"]
           and outer["byteOffset"] == span((c["start"], c["end"])) and outer["facts"].keys() == {key},
           "wrong call")
    fact = outer["facts"][key]
    _check(fact["complete"] and not fact["reasons"], "partial result")
    if key == "arity":
        points = {e["role"]: e["byteOffset"] for e in fact["evidence"]}
        actual = fact["comparison"]
        aligned = (points["declaration"] == span(c["target"]) and points["call"] == outer["byteOffset"]
                   and fact["parameters"] == fact["minArgs"] == fact["maxArgs"] == c["parameters"]
                   and fact["arguments"] == c["arguments"]
                   and fact["contract"] == ("compatible" if actual == "equal" else "incompatible"))
    else:
        args = fact["arguments"]
        actual = fact["verdict"]
        aligned = (fact["target"]["byteOffset"] == c["options"]["target"]
                   and len(args) == len(c["origins"])
                   and all(row["complete"] and row["index"] == i and row["path"]
                           and row["origin"]["byteOffset"] == span(c["origins"][i])
                           and row["expected"]["byteOffset"] == span(c["required"][i])
                           and row["parameter"]["byteOffset"] == span(c["formals"][i])
                           for i, row in enumerate(args)))
    return actual, aligned


def score(packet):
    tasks, files = panel()
    scan, reached = finite_positions.account(files, RULES, packet["hits"])
    _check(packet["answers"].keys() == reached, "unexpected decisions")
    parsed = {k: interpret(c, packet["answers"].get(k)) for k, c in tasks.items()}

    def evaluate(key, c, positive):
        truth = c["expected"]
        value, aligned = parsed[key]
        sent = value in positive or value == "unknown"
        regular = c["group"] == "regular"
        stats = Counter(inputs=1, selected=int(sent), missing=int(value is None))
        stats["regular" if regular else "guards"] += 1
        if regular:
            stats[paired._matrix(truth in positive, sent)] += 1
            stats["locate_" + paired._matrix(truth in positive, key in reached)] += 1
            stats["unknown" if value in (None, "unknown") else
                  "exact" if value == truth and aligned else "wrong"] += 1
        else:
            stats["guardFailures"] += int(value != "unknown")
        return stats

    results = dict(scan=scan)
    for topic, labels in (("count", {"more", "fewer"}), ("order", {"permuted"}),
                          ("replacement", {"duplicate", "different"})):
        fact = "arity" if topic == "count" else "argument_origins"
        rows = {k: c for k, c in tasks.items() if c["fact"] == fact}
        results[topic] = paired._summarize(rows, lambda k, c: evaluate(k, c, labels))
    return results


def layer(scores):
    data = []
    tasks, _ = panel()
    for question, code, fact in (("count", 685, "arity"), ("order", 683, "argument_origins")):
        for lang, groups in sorted(scores[question]["cells"].items()):
            total = sum(groups.values(), Counter())
            begin = next(c for c in tasks.values() if c["fact"] == fact and c["language"] == lang)
            key = "call-" + begin["file"].rsplit(".", 1)[1]
            data.append(dict(cwe=code, language=lang, previous="open", fact=fact, rule=key, kind=RULES[key],
                             selector="calls.yml", raw="replies.json.gz",
                             contract="fixed written count" if code == 685 else "explicit per-position declarations",
                             inputs=total["inputs"], positive=total["tp"] + total["fn"],
                             negative=total["tn"] + total["fp"], exact=total["exact"], unknown=total["unknown"],
                             wrong=total["wrong"], missed=total["fn"], retained=total["fp"],
                             missing=total["missing"], guards=total["guards"], guardFailures=total["guardFailures"]))
    return _json(data)


def capture(folder):
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "calls.yml").write_bytes(SELECTOR)
    tasks, files = panel()
    hits = finite_positions.collect(files, RULES)
    _, reached = finite_positions.account(files, RULES, hits)
    answers, times = {}, []
    for i in range(3):
        start = perf_counter_ns()
        run = {k: observe(c) for k, c in tasks.items() if k in reached}
        times.append(perf_counter_ns() - start)
        if i:
            _check(run == answers, "unstable evidence")
        answers = run
    packet = dict(hits=hits, answers=answers)
    scores = score(packet)
    checks = dict(engine=engine_digest(), registration=register(), timesNs=times, scores=atlas._hash(scores),
                  raw=branch_probe.save(folder / "replies.json.gz", packet))
    atlas._save(folder / "checks.json", checks)
    (folder / "layer.json").write_bytes(layer(scores))
    for k in ("count", "order"):
        print(k, dict(scores[k]["total"]))


def observations(folder=ROOT):
    checks = read(folder / "checks.json")
    _check(checks["registration"] == register() and (folder / "calls.yml").read_bytes() == SELECTOR,
           "changed questions or locator")
    scores = score(branch_probe.load(folder / "replies.json.gz", checks["raw"]))
    _check(atlas._hash(scores) == checks["scores"] and layer(scores) == (folder / "layer.json").read_bytes(),
           "changed scoring")
    return scores


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--capture", type=Path)
    cli.add_argument("--verify", type=Path, default=ROOT)
    args = cli.parse_args()
    if args.capture:
        capture(args.capture)
    else:
        print(json.dumps(observations(args.verify), sort_keys=True))
