"""One positional scan, then simultaneous event windows on the registered drawings."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from jstring import Inspector, Request
from . import (atlas, branch_probe, call_observations as loc, drawing_schedules as base,
               finite_positions as points, window_cards as cards)
from .replay import _check, _json
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "windows"
FACT = "interleavings"


def tasks():
    plan = base.register()
    original = {q["id"]: q for q in plan["queries"]}
    items = {}
    for c in cards.cards():
        q = c["query"]
        _check(q == original[q["id"]] and plan["labels"][q["id"]]["valid"], "different classroom input")
        items[q["id"] + "#" + str(c["start"])] = c
    _check(Counter(c["split"] for c in items.values()) == dict(calibration=40, held=818),
           "different window counts")
    for q in original.values():
        if not plan["labels"][q["id"]]["valid"]:
            items[q["id"]] = dict(query=q, start=0, split="guard")
    _check(len(items) == 998, "changed guards")
    return items, plan["labels"]


def population(items):
    files, needs = {}, {}
    for key, c in items.items():
        needs[key] = set()
        if c["split"] == "guard":
            continue
        q = c["query"]
        for site, steps in zip((q["target"], q["contract"]["peer"]), q["contract"]["lanes"], strict=True):
            source = q["files"][site["file"]]
            ext = site["file"].rsplit(".", 1)[1]
            identity = base.digest([ext, source])
            name = "Frame" + identity + "." + ext
            needs[key].add(identity)
            _, _, required = files.setdefault(name, (identity, source, set()))
            for step in steps:
                i, j = step["start"], step["end"]
                j -= int(source.encode()[j-1:j] == b";")
                required.add(("call-" + ext, i, j))
    return {k: (v, source, sorted(sites)) for k,(v,source,sites) in files.items()}, needs


def register(items):
    modules = (cards, base, points, loc)
    return dict(scripts={p.name:digest(p) for p in (Path(__file__), *(Path(m.__file__) for m in modules))},
                tasks=base.digest(items), rules=base.digest(loc.RULES))


def check_window(card, result):
    w = result["window"]
    if type(w["startIndex"]) is not int or card["start"] != w["startIndex"] or card["regions"] != w["regions"]:
        return False
    ends = w["witnesses"]
    if type(ends) is not list or [p["region"] for p in ends] != w["regions"]:
        return False
    for p in ends:
        region, progress = cards.verify(card, p["schedule"])
        if region != p["region"] or base.encode(progress) != base.encode(p["progress"]):
            return False
    return True


def evaluate(c, labels, answer, located):
    q = c["query"]
    regular = c["split"] != "guard"
    counts = Counter(inputs=1, guards=int(not regular), missing=int(not located))
    solved = answer is not None and answer["reason"] == "solved"
    if not regular:
        _check(answer is not None and answer["reason"] in
               {"solved", "invalid_input", "unsupported", "exhausted", "indeterminate", "invalid_source"},
               "unverified control")
        counts["guardFailures"] = int(solved)
        return counts
    _check(located == (answer is not None), "reply and source position disagree")
    positive = "inside" in c["regions"]
    counts["positive" if positive else "negative"] = 1
    if solved:
        result = answer["proof"]
        _check(result["complete"] is True and result["assumptions"], "partial result")
        good = not base.check(q, labels[q["id"]], result)
        try:
            good = good and check_window(c, result)
        except (ValueError, TypeError, KeyError, IndexError):
            good = False
        counts["exact" if good else "wrong"] = 1
        regions = result.get("window", {}).get("regions", [])
        counts["certificates"] = len(result.get("window", {}).get("witnesses", []))
    else:
        counts["unknown"] = 1
        regions = []
    counts["unobserved"] = int("unobserved" in regions)
    for mode, selected in (("marginal", c["marginal"]), ("joint", not regions or "inside" in regions),
                           ("review", not regions or "inside" in regions or "unobserved" in regions)):
        column = ("tp" if positive else "fp") if selected else ("fn" if positive else "tn")
        counts[mode + "_" + column] = 1
    return counts


def score(packet, items, labels):
    files, needs = population(items)
    scan, reached = points.account(files, loc.RULES, packet["hits"])
    _check(items.keys() == packet["answers"].keys(), "different window ledger")
    total, splits, cells = Counter(), defaultdict(Counter), defaultdict(Counter)
    for key, c in items.items():
        row = evaluate(c, labels, packet["answers"][key], needs[key] <= reached)
        splits[c["split"]].update(row)
        cells[c["query"]["lang"]].update(row)
        total.update(row)
    return dict(total=total, splits=dict(splits), cells=dict(cells), scan=scan)


def layer(scores):
    rows = []
    for lang, counts in sorted(scores["cells"].items()):
        rule = "call-" + base.FILES[lang]
        rows.append(dict(cwe=367, language=lang, previous="open", fact=FACT, rule=rule, kind=loc.RULES[rule],
                         selector="positions.yml", raw="replies.json.gz", contract=dict(model="drawing-window"),
                         missed=counts["review_fn"], retained=counts["review_fp"],
                         **{k:counts[k] for k in ("inputs","positive","negative","exact","wrong","unknown",
                                                   "missing","guards","guardFailures")}))
    return _json(rows)


def capture(folder):
    items, labels = tasks()
    files, needs = population(items)
    start = perf_counter_ns()
    hits = points.collect(files, loc.RULES)
    times = dict(locate=perf_counter_ns()-start)
    _, reached = points.account(files, loc.RULES, hits)
    batches, answers = defaultdict(list), {}
    for key, c in items.items():
        if needs[key] <= reached:
            q = c["query"]
            t = q["target"]
            spec = dict(q["contract"], windowStart=c["start"])
            batches[base.digest(q["files"])].append((key, Request(t["file"], t["start"], t["end"], FACT, spec)))
        else:
            answers[key] = None
    start = perf_counter_ns()
    for batch in batches.values():
        view = Inspector(items[batch[0][0]]["query"]["files"])
        responses = view.decide_many([req for _,req in batch])
        for (key,_), reply in zip(batch, responses, strict=True):
            data = reply.to_dict()
            answers[key] = dict(reason=data["reason"], proof=data["answer"]["facts"][FACT]
                                if data["reason"] == "solved" else None)
    times["analysis"] = perf_counter_ns()-start
    packet = dict(hits=hits, answers=answers)
    scores = score(packet, items, labels)
    folder.mkdir(parents=True, exist_ok=False)
    (folder/"positions.yml").write_bytes(loc.SELECTOR)
    (folder/"layer.json").write_bytes(layer(scores))
    atlas._save(folder/"checks.json", dict(engine=engine_digest(), registration=register(items), timesNs=times,
                raw=branch_probe.save(folder/"replies.json.gz", packet), scores=atlas._hash(scores)))


def observations(folder=ROOT):
    check = read(folder/"checks.json")
    items, labels = tasks()
    _check(check["registration"] == register(items) and (folder/"positions.yml").read_bytes() == loc.SELECTOR,
           "changed schedule protocol")
    scores = score(branch_probe.load(folder/"replies.json.gz", check["raw"]), items, labels)
    _check(atlas._hash(scores) == check["scores"] and layer(scores) == (folder/"layer.json").read_bytes(),
           "changed schedule scores")
    return scores


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path)
    args = parser.parse_args()
    if args.capture:
        capture(args.capture)
    print(dict(observations(args.capture or ROOT)["total"]))
